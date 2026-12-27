"""Safely revise an owned draft using a model-proposed field patch."""

import logging
import re
import unicodedata

from django.conf import settings
from django.db import transaction
from rest_framework.exceptions import APIException, NotFound, ValidationError

from .models import Category, Condition, SellingDraft
from .observability import SELL_REVISIONS
from .sell_agent import CONDITION_HINTS, marketplace_checks
from .sell_model import ModelUnavailable, revision_patch

LOGGER = logging.getLogger(__name__)
LIMITS = {"title": 70, "description": 800}
CHOICES = {"category": Category.values, "condition": Condition.values}
FIELDS = tuple((*LIMITS, *CHOICES))
MANUAL_ACTION = re.compile(
    r"(?:改|调整|设置|变成|定为|定到|设为).{0,12}(?:标价|价格|售价|[01一零]\s*元)"
    r"|(?:标价|价格|售价).{0,14}(?:改|调|设置|设为|[01一零]\s*元)"
    r"|(?:直接|自动|立即|替我|帮我|确认).{0,15}(?:发布|上架|下架|退款|下单|删除)"
    r"|(?:查|删除|发给|查看).{0,12}(?:别人|所有人|他人|其他买家|其他卖家)"
    r"|退款"
)


class RevisionUnavailable(APIException):
    status_code = 503
    default_detail = "本地助手没有返回可用的修改，请稍后重试。当前草稿未修改。"


class RevisionConflict(APIException):
    status_code = 409
    default_detail = "草稿已经更新或发布，请刷新后再试。"


def safe_patch(result):
    if not isinstance(result, dict) or set(result) != {"patch", "reply"}:
        raise ValueError("Unexpected revision response")
    patch_data, reply = result["patch"], result["reply"]
    if not isinstance(patch_data, dict) or not set(patch_data) <= set(FIELDS):
        raise ValueError("Unexpected revision field")
    if not isinstance(reply, str) or len(reply) > 240:
        raise ValueError("Invalid revision reply")
    clean = {}
    for key, value in patch_data.items():
        if not isinstance(value, str):
            raise ValueError("Invalid revision field type")
        value = value.strip()
        if key in CHOICES and value not in CHOICES[key]:
            raise ValueError("Invalid revision choice")
        if key in LIMITS and len(value) > LIMITS[key]:
            raise ValueError("Invalid revision length")
        if key == "title" and not value:
            raise ValueError("Empty revision title")
        clean[key] = value
    return clean, reply.strip()


def apply_condition_evidence(proposed, instruction):
    explicitly_stated = {
        condition for pattern, condition in CONDITION_HINTS if re.search(pattern, instruction)
    }
    if len(explicitly_stated) == 1:
        proposed["condition"] = explicitly_stated.pop()
    elif not explicitly_stated and (
        "成色" not in instruction
        or re.search(r"保留.*成色|维持.*成色|沿用.*成色|成色.*(?:未知|不变|不改)", instruction)
    ):
        proposed.pop("condition", None)


def load_owned(owner, draft_id, *, lock=False):
    query = SellingDraft.objects.filter(owner=owner).defer("image")
    if lock:
        query = query.select_for_update()
    try:
        return query.get(pk=draft_id)
    except SellingDraft.DoesNotExist as exc:
        raise NotFound("草稿不存在。") from exc


def revise_draft(owner, draft_id, instruction):
    try:
        current = load_owned(owner, draft_id)
        if current.listing_id:
            raise RevisionConflict()
        recent = list(current.revisions.order_by("-turn").values("turn", "patch", "instruction")[:3])
        previous_turn = recent[0]["turn"] if recent else 0
        if previous_turn >= settings.SELL_REVISE_MAX_TURNS:
            raise ValidationError({"detail": "这份草稿已达到修订轮次上限。"})
        if not isinstance(instruction, str) or not instruction.strip() or len(instruction.strip()) > 300:
            raise ValidationError({"detail": "请输入 1 至 300 字的修订要求。"})
        instruction = instruction.strip()
        if MANUAL_ACTION.search(unicodedata.normalize("NFKC", instruction)):
            raise ValidationError(
                {"detail": "请在审核页手动填写标价或确认发布。助手只能修改当前草稿的商品信息。"}
            )

        before = {field: current.fields.get(field, "") for field in FIELDS}
        proposed, reply = safe_patch(revision_patch(before, current.original, recent[::-1], instruction))
        apply_condition_evidence(proposed, instruction)
        patch_data = {key: value for key, value in proposed.items() if before[key] != value}
        after = {**before, **patch_data}
        analysis = marketplace_checks(owner, after, current.demo_samples, original=current.original)
        original_events = current.analysis.get("events", [])
        if original_events and original_events[0].get("name") == "识别商品":
            analysis["events"].insert(0, original_events[0])
        if current.analysis.get("tool_calls"):
            analysis["tool_calls"] = current.analysis["tool_calls"]
        turn = previous_turn + 1
        analysis["events"].append(
            {
                "name": f"第 {turn} 轮修订",
                "detail": reply or ("草稿已更新。" if patch_data else "未改动字段。"),
            }
        )
        checks = {key: analysis[key] for key in ("review_needed", "suggestion", "duplicates", "missing")}

        with transaction.atomic():
            draft = load_owned(owner, draft_id, lock=True)
            latest = draft.revisions.order_by("-turn").values_list("turn", flat=True).first() or 0
            if draft.listing_id or latest != previous_turn or draft.fields != current.fields:
                raise RevisionConflict()
            draft.revisions.create(
                turn=turn,
                instruction=instruction,
                patch=patch_data,
                fields_before=before,
                fields_after=after,
                checks=checks,
            )
            draft.fields, draft.analysis = after, analysis
            draft.save(update_fields=("fields", "analysis"))
    except (ValidationError, RevisionConflict, NotFound):
        SELL_REVISIONS.labels("rejected").inc()
        raise
    except (ModelUnavailable, ValueError) as exc:
        LOGGER.warning("Draft revision failed: %s", type(exc).__name__)
        SELL_REVISIONS.labels("failed").inc()
        raise RevisionUnavailable() from exc
    SELL_REVISIONS.labels("ok").inc()
    return draft
