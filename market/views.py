from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import Http404, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from .demo import DEMO_USERS
from .forms import ListingForm, PriceForm, SignupForm
from .live import participating_orders
from .models import Category, Listing
from .payments import simulate_success
from .pricing import PRICING_DAYS, PRICING_LIMIT, PRICING_MIN, estimate_price
from .services import (
    OrderConflict,
    add_order_note,
    change_order,
    create_market_listing,
    reserve_listing,
    set_listing_visibility,
)


def after_login(request):
    target = request.POST.get("next", "")
    if target.startswith("/") and url_has_allowed_host_and_scheme(target, {request.get_host()}):
        return redirect(target)
    return redirect("catalog")


@require_POST
def demo_login(request, role):
    if not settings.DEMO_MODE or role not in DEMO_USERS:
        raise Http404
    user = get_object_or_404(get_user_model(), username=DEMO_USERS[role], is_active=True)
    if user.has_usable_password():
        raise Http404
    login(request, user)
    return after_login(request)


@require_GET
def catalog(request):
    if settings.MARKET_USE_SPA and request.GET.get("legacy") != "1":
        query = request.GET.urlencode()
        return redirect("/app/" + ("?" + query if query else ""))
    category = request.GET.get("category", "")
    if category not in Category.values:
        category = ""
    term = request.GET.get("q", "").strip()[:70]
    sort = request.GET.get("sort", "recent")
    ordering = {
        "recent": ("-created_at", "-pk"),
        "low": ("price", "-pk"),
        "high": ("-price", "-pk"),
    }.get(sort, ("-created_at", "-pk"))
    listings = Listing.objects.filter(state=Listing.State.ON_SALE).select_related("seller")
    if category:
        listings = listings.filter(category=category)
    if term:
        listings = listings.filter(Q(title__icontains=term) | Q(description__icontains=term))
    page = Paginator(listings.order_by(*ordering), 9).get_page(request.GET.get("page"))
    return render(
        request,
        "market/catalog.html",
        {
            "page": page,
            "categories": Category.choices,
            "selected_category": category,
            "term": term,
            "sort": sort,
        },
    )


@require_http_methods(["GET", "POST"])
def signup(request):
    if request.user.is_authenticated:
        return redirect("catalog")
    form = SignupForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        return after_login(request)
    return render(request, "market/signup.html", {"form": form})


@require_GET
def listing_detail(request, pk):
    listing = get_object_or_404(Listing.objects.select_related("seller"), pk=pk)
    if listing.state == Listing.State.OFFLINE and listing.seller_id != request.user.pk:
        raise Http404
    return render(request, "market/listing.html", {"item": listing})


@login_required
@require_http_methods(["GET", "POST"])
def create_listing(request):
    initial = {}
    for field in ("category", "condition", "price", "title"):
        if field in request.GET:
            initial[field] = request.GET[field][:70]
    form = ListingForm(
        request.POST if request.method == "POST" else None, request.FILES or None, initial=initial
    )
    if request.method == "POST" and form.is_valid():
        listing = create_market_listing(form, request.user)
        messages.success(request, "商品已发布。")
        return redirect(listing)
    return render(request, "market/new.html", {"form": form})


@login_required
@require_POST
def reserve(request, pk):
    try:
        order, created = reserve_listing(listing_id=pk, buyer=request.user, version=read_version(request))
    except Listing.DoesNotExist as exc:
        raise Http404 from exc
    except OrderConflict as exc:
        messages.error(request, str(exc))
        return redirect("listing_detail", pk=pk)
    if created:
        messages.success(request, "预订成功。请和卖家线下交接。")
    return redirect(order)


def _visible_orders(user):
    return participating_orders(user).select_related("listing", "listing__seller", "buyer")


@login_required
@require_GET
def orders(request):
    records = _visible_orders(request.user).exclude(listing__demo_key__startswith="historical-")
    role = request.GET.get("role", "all")
    if role == "buy":
        records = records.filter(buyer=request.user)
    elif role == "sell":
        records = records.filter(listing__seller=request.user)
    else:
        role = "all"
    page = Paginator(records, 12).get_page(request.GET.get("page"))
    return render(request, "market/orders.html", {"page": page, "role": role})


@login_required
@require_GET
def order_detail(request, pk):
    order = get_object_or_404(_visible_orders(request.user), pk=pk)
    return render(
        request,
        "market/order.html",
        {
            "order": order,
            "is_seller": order.listing.seller_id == request.user.pk,
            "events": order.events.select_related("actor"),
            "notes": order.notes.select_related("author"),
        },
    )


@login_required
@require_POST
def demo_pay(request, pk):
    order = get_object_or_404(_visible_orders(request.user), pk=pk)
    try:
        simulate_success(order, request.user)
    except PermissionError:
        return HttpResponseForbidden("演示支付仅对买家开放。")
    except OrderConflict as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, "模拟支付成功，款项由平台担保。")
    return redirect(order)


@login_required
@require_POST
def order_transition(request, pk, action):
    if action not in {"complete", "cancel"}:
        raise Http404
    get_object_or_404(_visible_orders(request.user), pk=pk)
    try:
        order, changed = change_order(order_id=pk, actor=request.user, action=action)
    except PermissionError:
        return HttpResponseForbidden("当前账号无权操作此订单。")
    except OrderConflict as exc:
        messages.error(request, str(exc))
        return redirect("order_detail", pk=pk)
    if changed:
        messages.success(request, "订单状态已更新。")
    return redirect(order)


@require_GET
def price_guide(request):
    submitted = "category" in request.GET or "condition" in request.GET or "sample" in request.GET
    form = PriceForm(request.GET if submitted else None)
    result = demo = None
    if form.is_valid():
        data = form.cleaned_data
        demo = data["sample"] == "demo"
        result = estimate_price(
            category=data["category"], condition=data["condition"], demo=demo, title=data["title"]
        )
    return render(
        request,
        "market/pricing.html",
        {
            "form": form,
            "result": result,
            "demo": demo,
            "days": PRICING_DAYS,
            "min_samples": PRICING_MIN,
            "max_samples": PRICING_LIMIT,
        },
    )


def read_version(request):
    value = request.POST.get("version", "")
    return int(value) if value.isdecimal() and len(value) <= 10 else 0


@login_required
@require_GET
def mine(request):
    listings = request.user.listings.exclude(demo_key__startswith="historical-")
    page = Paginator(listings, 12).get_page(request.GET.get("page"))
    return render(request, "market/mine.html", {"page": page})


@login_required
@require_POST
def visibility(request, pk):
    item = get_object_or_404(Listing, pk=pk, seller=request.user)
    key = request.POST.get("action", "")
    if key not in {"hide", "show"}:
        raise Http404
    updated = set_listing_visibility(
        listing_id=item.pk,
        seller=request.user,
        version=read_version(request),
        show=key == "show",
    )
    if not updated:
        messages.error(request, "商品状态有变化，请核对后重试。")
    return redirect("mine")


@login_required
@require_POST
def add_note(request, pk):
    order = get_object_or_404(_visible_orders(request.user), pk=pk)
    try:
        add_order_note(order_id=order.pk, actor=request.user, content=request.POST.get("content", ""))
    except (OrderConflict, ValueError) as exc:
        messages.error(request, str(exc))
    return redirect(order)
