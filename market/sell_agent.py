"""Plan a listing, run read-only marketplace tools, and prepare a reviewable draft."""

import re
import unicodedata
from io import BytesIO
from time import perf_counter

from django.conf import settings
from django.db import DatabaseError
from PIL import Image

from .demo import DEMO_USERS
from .models import Category, Condition, Listing
from .observability import SELL_DRAFT_DURATION, SELL_DRAFT_RUNS, SELL_TOOL_CALLS
from .pricing import PRICING_MIN, estimate_price
from .sell_model import ModelUnavailable, analyze_item, choose_marketplace_tools, choose_optional_tools
from .sell_tools import get_market_stats, list_active_competition

ITEM_HINTS = (
    ("羽毛球拍", Category.SPORTS),
    ("篮球", Category.SPORTS),
    ("耳机", Category.ELECTRONICS),
    ("键盘", Category.ELECTRONICS),
    ("相机", Category.ELECTRONICS),
    ("鼠标", Category.ELECTRONICS),
    ("台灯", Category.DORM),
    ("帆布包", Category.DORM),
    ("教材", Category.BOOKS),
    ("笔记本", Category.BOOKS),
)
CONDITION_HINTS = (
    (r"有.{0,6}(?:划痕|使用痕迹)|明显磨损|有瑕疵|七成新", Condition.FAIR),
    (r"(?<!不)(?<!非)(?:近全新|九五新|几乎没用|未拆封|只用过.{0,4}次)", Condition.LIKE_NEW),
    (r"(?<!不)(?:成色良好|保存良好|状态良好|九成新|八成新)", Condition.GOOD),
)
RESTRICTED_TERMS = ("代考服务", "代写论文", "出售银行卡", "出售考试答案")
EXAMPLE_TEXT = "打算出一副头戴式蓝牙耳机，成色良好，自习时戴过一学期。想在图书馆门口交接。"


def demo_example():
    with Image.open(settings.BASE_DIR / "static" / "market" / "products.png") as sheet:
        photo = sheet.crop((0, 0, sheet.width // 3, sheet.height // 3)).convert("RGB")
        output = BytesIO()
        photo.save(output, format="JPEG", quality=88)
        return EXAMPLE_TEXT, output.getvalue()


def normal_title(value):
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", value).casefold())


def duplicate_listings(owner, title, category):
    products = owner.listings.filter(
        state__in=[Listing.State.ON_SALE, Listing.State.RESERVED],
        category=category,
    ).values_list("pk", "title")
    normalized = normal_title(title)
    return [pk for pk, other_title in products[:200] if normal_title(other_title) == normalized]


def contains_restricted_offer(title, description):
    content = normal_title(title + description)
    return any(term in content for term in RESTRICTED_TERMS)


def stated_condition(description):
    for pattern, value in CONDITION_HINTS:
        if re.search(pattern, description):
            return value
    return ""


def offline_fields(description):
    """Keep the original wording and only fill fields with explicit textual clues."""
    title, category = "", ""
    for keyword, possible_category in ITEM_HINTS:
        match = re.search(r"[\u4e00-\u9fff]{0,8}" + keyword, description)
        if match:
            # Common longer names help the existing comparable-sale search.
            known_name = next(
                (
                    name
                    for name in ("头戴式蓝牙耳机", "轻量羽毛球拍", "橘色蘑菇台灯", "机械键盘", "高等数学教材")
                    if name in match[0]
                ),
                keyword,
            )
            title, category = known_name, possible_category
            break
    condition = stated_condition(description)
    return {
        "title": title,
        "category": category,
        "condition": condition,
        "description": description[:800],
        "next_step": "compare" if all((title, category, condition)) else "ask",
    }


class MarketplaceToolUnavailable(ModelUnavailable):
    """An allowed read-only tool could not execute."""


def check_draft_policy(fields, original):
    return contains_restricted_offer("", original) or contains_restricted_offer(
        fields["title"],
        fields["description"],
    )


def comparable_sales(fields, demo):
    return estimate_price(
        title=fields["title"], category=fields["category"], condition=fields["condition"], demo=demo
    )


def draft_tool_results(owner, fields, demo, original, on_event=None):
    results = {}
    can_check_duplicate = bool(fields["title"] and fields["category"])
    can_compare = (
        can_check_duplicate
        and fields["condition"]
        and fields["next_step"] == "compare"
        and not check_draft_policy(fields, original)
    )

    def run_tool(name, results):
        labels = {
            "check_policy": "发布规则检查",
            "search_similar_sales": "检索相似成交",
            "check_duplicate": "检查重复发布",
            "get_market_stats": "同类成交统计",
            "list_active_competition": "同类在售概况",
        }
        label = labels.get(name, "只读检查")
        SELL_TOOL_CALLS.labels(name if name in labels else "other").inc()
        started = perf_counter()
        ok = False
        detail = "本次工具未能完成。"
        try:
            if name == "check_policy":
                review = check_draft_policy(fields, original)
                data = {"review_needed": review}
                detail = "需要人工复核。" if review else "通过基础关键词检查。"
            elif name == "search_similar_sales":
                quote = results[name] = comparable_sales(fields, demo)
                data = {
                    "matched": len(quote["samples"]),
                    "suggestion": str(quote["suggestion"]) if quote["suggestion"] is not None else None,
                }
                detail = f"匹配 {data['matched']} 笔成交。"
            elif name == "check_duplicate":
                duplicates = results[name] = duplicate_listings(owner, fields["title"], fields["category"])
                data = {"duplicates": len(duplicates)}
                detail = f"本账号有 {data['duplicates']} 件同名商品。"
            elif name == "get_market_stats":
                data = results[name] = get_market_stats(fields["category"], fields["condition"], demo)
                detail = (
                    f"近 30 天 {data['count']} 笔，中位价 {data['median']} 元。"
                    if data["available"]
                    else data["reason"]
                )
            elif name == "list_active_competition":
                data = results[name] = list_active_competition(owner, fields["category"], demo)
                detail = (
                    f"其他卖家有 {data['count']} 件在售，中位价 {data['median']} 元。"
                    if data["available"]
                    else data["reason"]
                )
            else:
                raise MarketplaceToolUnavailable
            ok = True
            return data
        except (DatabaseError, OSError) as exc:
            raise MarketplaceToolUnavailable from exc
        finally:
            if on_event is not None:
                on_event(
                    "tool",
                    {
                        "name": name,
                        "label": label,
                        "ok": ok,
                        "ms": round((perf_counter() - started) * 1000),
                        "detail": detail,
                    },
                )

    context = {key: fields[key] for key in ("title", "category", "condition")}
    core = {"check_policy"}
    optional = set()
    if can_compare:
        core.add("search_similar_sales")
        optional.add("get_market_stats")
    if can_check_duplicate:
        core.add("check_duplicate")
        optional.add("list_active_competition")
    used = choose_marketplace_tools(context, core, lambda name: run_tool(name, results))
    if not optional:
        return results, used
    extra = {}
    try:
        extra_used = choose_optional_tools(context, optional, lambda name: run_tool(name, extra))
    except ModelUnavailable:
        return results, used
    return results | extra, used + extra_used


def marketplace_checks(owner, fields, demo, plan="compare", *, original="", tool_results=None):
    title = fields["title"]
    category = fields["category"]
    condition = fields["condition"]
    review_needed = check_draft_policy(fields, original)
    missing = [
        label for value, label in ((title, "商品名称"), (category, "分类"), (condition, "成色")) if not value
    ]
    result = {
        "samples": [],
        "candidates": 0,
        "suggestion": "",
        "duplicates": [],
        "review_needed": review_needed,
        "missing": missing,
        "events": [],
    }
    result["events"].append(
        {
            "name": "发布规则检查",
            "detail": "发现需修改或人工复核的描述。" if review_needed else "通过基础关键词检查，请核对描述。",
        }
    )
    if plan == "ask" or missing:
        result["events"].append({"name": "补全资料", "detail": "确认品名、分类和成色后，再检索成交。"})
    elif not review_needed and (tool_results is None or "search_similar_sales" in tool_results):
        retrieved = (
            comparable_sales(fields, demo) if tool_results is None else tool_results["search_similar_sales"]
        )
        suggestion = retrieved["suggestion"]
        result.update(
            candidates=retrieved["candidates"],
            pricing_mode=retrieved.get("mode", "tfidf"),
            suggestion=f"{suggestion:.2f}" if suggestion is not None else "",
            samples=[
                {**entry, "price": f"{entry['price']:.2f}", "date": entry["date"].date().isoformat()}
                for entry in retrieved["samples"]
            ],
        )
        count = len(result["samples"])
        detail = (
            f"匹配 {count} 笔成交，计算中位数。"
            if suggestion is not None
            else (f"找到 {count} 笔，少于 {PRICING_MIN} 笔，等待卖家填写价格。")
        )
        result["events"].append({"name": "检索相似成交", "detail": detail})
    if title and category and (tool_results is None or "check_duplicate" in tool_results):
        result["duplicates"] = (
            duplicate_listings(owner, title, category)
            if tool_results is None
            else tool_results["check_duplicate"]
        )
        detail = (
            f"本账号有 {len(result['duplicates'])} 件同名在售或预订商品。"
            if result["duplicates"]
            else "本账号没有同名在售或预订商品。"
        )
        result["events"].append({"name": "检查重复发布", "detail": detail})
    if tool_results:
        for tool, key, label in (
            ("get_market_stats", "market_stats", "同类成交统计"),
            ("list_active_competition", "competition", "同类在售概况"),
        ):
            if tool not in tool_results:
                continue
            data = result[key] = tool_results[tool]
            if data["available"]:
                detail = (
                    f"样本 {data['count']} 笔，中位价 {data['median']} 元。"
                    if key == "market_stats"
                    else (
                        f"其他卖家在售 {data['count']} 件，最低价 {data['min']} 元，中位价 {data['median']} 元。"
                    )
                )
            else:
                detail = data["reason"]
            result["events"].append({"name": label, "detail": detail})
    return result


def start_draft(owner, description, photo, demo, example=False, *, on_event=None):
    start = perf_counter()
    tool_results = None
    used = []
    mode = "model"
    outcome = "error"
    detail = "由本地视觉模型整理商品字段，等待卖家核对。"
    try:
        try:
            fields = analyze_item(description, photo)
            fields["condition"] = stated_condition(description)
            fields["description"] = fields["description"] or description
        except ModelUnavailable:
            fields = offline_fields(description)
            mode = "fallback"
            detail = "本地模型暂未返回结果，使用文字规则，缺失字段可手动编辑。"
        if on_event is not None:
            on_event(
                "stage",
                {
                    "stage": "extract",
                    "status": "done",
                    "engine": mode,
                    "ms": round((perf_counter() - start) * 1000),
                    "detail": detail,
                },
            )
        if mode == "model" and settings.SELL_TOOL_CALLING:
            try:
                tool_results, used = draft_tool_results(owner, fields, demo, description, on_event)
            except ModelUnavailable as exc:
                tool_results = {} if isinstance(exc, MarketplaceToolUnavailable) else None
                mode = "fallback"
                detail = "工具流程暂未完成，保留已识别字段，等待卖家核对。"
        timing = round((perf_counter() - start) * 1000)
        result = marketplace_checks(
            owner, fields, demo, plan=fields.pop("next_step"), original=description, tool_results=tool_results
        )
        result["events"].insert(0, {"name": "识别商品", "detail": detail, "ms": timing})
        if used:
            result["tool_calls"] = used
            result["events"].insert(1, {"name": "多轮工具调用", "detail": " → ".join(used)})
        draft = owner.selling_drafts.create(
            original=description,
            image=photo or b"",
            fields=fields,
            analysis=result,
            engine=mode,
            demo_samples=demo,
            example=example,
        )
        outcome = "ok"
        return draft
    finally:
        SELL_DRAFT_RUNS.labels(mode, outcome).inc()
        SELL_DRAFT_DURATION.labels(mode).observe(perf_counter() - start)


def infer_demo(owner, requested=False):
    return bool(settings.DEMO_MODE and (requested or owner.username in DEMO_USERS.values()))
