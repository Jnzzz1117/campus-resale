from uuid import uuid4

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.files.base import ContentFile
from django.db import transaction
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods

from .demo import DEMO_USERS
from .live import invalidate_catalog
from .sell_agent import (
    contains_restricted_offer,
    demo_example,
    duplicate_listings,
    infer_demo,
    marketplace_checks,
    start_draft,
)
from .sell_forms import SellInputForm, SellReviewForm
from .sell_model import model_ready


@login_required
@never_cache
@require_http_methods(["GET", "POST"])
def sell(request):
    creating = request.method == "POST"
    form = SellInputForm(
        request.POST if creating else None, request.FILES or None, initial={"demo": infer_demo(request.user)}
    )
    if creating:
        example = request.POST.get("mode") == "example"
        if example:
            if not settings.DEMO_MODE:
                raise Http404
            original, photo = demo_example()
            demo = True
        elif form.is_valid():
            original = form.cleaned_data["description"]
            file = form.cleaned_data["photo"]
            photo = file.read() if file else None
            demo = infer_demo(request.user, form.cleaned_data["demo"])
        else:
            return render(request, "market/sell.html", {"form": form, "ready": model_ready()})
        draft = start_draft(request.user, original, photo, demo, example=example)
        return redirect("sell_review", pk=draft.pk)
    recent = request.user.selling_drafts.filter(listing__isnull=True).defer("image")[:4]
    return render(request, "market/sell.html", {"form": form, "recent": recent, "ready": model_ready()})


def _review_context(form, draft):
    return {
        "form": form,
        "draft": draft,
        "result": draft.analysis,
        "has_photo": bool(draft.image),
        "model_name": settings.SELL_MODEL_NAME,
    }


@transaction.atomic
def publish_draft(request, draft_id, form):
    draft = get_object_or_404(request.user.selling_drafts.select_for_update(), pk=draft_id)
    if draft.listing_id:
        # A refresh/double-click on the confirmed draft reuses the same listing.
        return draft.listing

    data = form.cleaned_data
    if not data["description"]:
        form.add_error("description", "请补充商品描述。")
    if data["price"] is None:
        form.add_error("price", "请填写你确认的价格。")
    if contains_restricted_offer(data["title"], data["description"]):
        form.add_error("description", "信息含有本平台限制的交易内容，请核对品名和描述。")
    if duplicate_listings(request.user, data["title"], data["category"]) and not data["allow_duplicate"]:
        form.add_error("allow_duplicate", "发现同名在售或预订商品。请核对后再决定是否继续。")
    if form.errors:
        return None

    listing = form.save(commit=False)
    listing.seller = request.user
    listing.is_demo = draft.example or request.user.username in DEMO_USERS.values()
    if draft.image:
        listing.photo = ContentFile(bytes(draft.image), name=f"{uuid4().hex}.jpg")
    listing.save()
    draft.listing = listing
    draft.image = b""
    draft.save(update_fields=["listing", "image"])
    invalidate_catalog()
    return listing


@login_required
@never_cache
@require_http_methods(["GET", "POST"])
def review(request, pk):
    draft = get_object_or_404(request.user.selling_drafts, pk=pk)
    if draft.listing_id:
        return redirect(draft.listing)
    form = SellReviewForm(
        request.POST if request.method == "POST" else None,
        initial={**draft.fields, "price": draft.analysis["suggestion"]},
    )
    if request.method == "POST":
        action = request.POST.get("action")
        if action not in {"refresh", "publish"}:
            raise Http404
        if form.is_valid():
            if action == "publish":
                listing = publish_draft(request, draft.pk, form)
                if listing:
                    messages.success(request, "已按你确认的信息发布。")
                    return redirect(listing)
            else:
                fields = {
                    key: form.cleaned_data[key] for key in ("title", "category", "condition", "description")
                }
                result = marketplace_checks(request.user, fields, draft.demo_samples)
                first_step = draft.analysis["events"][:1]
                result["events"] = first_step + result["events"]
                # A review can take place in multiple tabs. Do not rewrite a published draft.
                request.user.selling_drafts.filter(pk=draft.pk, listing__isnull=True).update(
                    fields=fields,
                    analysis=result,
                )
                return redirect("sell_review", pk=draft.pk)
    return render(request, "market/sell_review.html", _review_context(form, draft))


@login_required
@never_cache
@require_GET
def draft_image(request, pk):
    draft = get_object_or_404(request.user.selling_drafts.only("image"), pk=pk, listing__isnull=True)
    if not draft.image:
        raise Http404
    return HttpResponse(bytes(draft.image), content_type="image/jpeg")
