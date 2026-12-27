import hashlib

from django.conf import settings
from django.core.cache import cache
from django.core.paginator import Paginator
from django.db import connection
from django.db.models import Prefetch, Q
from django.shortcuts import get_object_or_404
from django.utils.cache import patch_cache_control
from drf_spectacular.utils import OpenApiParameter, OpenApiTypes, extend_schema, extend_schema_view
from redis.exceptions import RedisError
from rest_framework import status, viewsets
from rest_framework.decorators import action, api_view, parser_classes, permission_classes, throttle_classes
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.negotiation import DefaultContentNegotiation
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .api_serializers import (
    DraftInput,
    DraftReviewInput,
    DraftRevisionInput,
    ListingData,
    ListingInput,
    ListingPage,
    NoteData,
    NoteInput,
    OrderData,
    OrderPage,
    OrderSummary,
    PaymentData,
    PaymentEnvelope,
    PriceInput,
    ReservationInput,
    TransitionInput,
    VisibilityInput,
    WalletData,
)
from .forms import ListingForm, PriceForm
from .ledger import wallet_balance, wallet_code
from .live import CATALOG_GENERATION, catalog_benchmark_run, participating_orders
from .models import Category, Condition, Listing, OrderEvent, Posting
from .observability import CACHE
from .payments import simulate_success, start_payment
from .pricing import PRICING_DAYS, PRICING_MIN, estimate_price
from .sell_agent import demo_example, infer_demo, marketplace_checks, start_draft
from .sell_forms import SellInputForm, SellReviewForm
from .sell_model import model_ready
from .sell_revision import revise_draft
from .sell_stream import stream_draft
from .sell_views import publish_draft
from .services import (
    OrderConflict,
    add_order_note,
    change_order,
    create_market_listing,
    reserve_listing,
    set_listing_visibility,
)
from .throttles import DraftCreateThrottle, DraftReviseThrottle, MarketplaceThrottle


def valid(form):
    if not form.is_valid():
        raise ValidationError(form.errors.get_json_data())
    return form.cleaned_data


def private(data, **kwargs):
    response = Response(data, **kwargs)
    patch_cache_control(response, private=True, no_store=True)
    return response


def paged(queryset, number, serializer, size=12):
    page = Paginator(queryset, size).get_page(number)
    return {
        "count": page.paginator.count,
        "page": page.number,
        "pages": page.paginator.num_pages,
        "results": list(serializer(page.object_list, many=True).data),
    }


@extend_schema_view(
    list=extend_schema(
        responses=ListingPage,
        parameters=[
            OpenApiParameter("category", str),
            OpenApiParameter("q", str),
            OpenApiParameter("sort", str),
            OpenApiParameter("page", int),
        ],
    ),
    create=extend_schema(request=ListingInput, responses={201: ListingData}),
)
class Listings(viewsets.GenericViewSet):
    lookup_value_converter = "int"
    serializer_class = ListingData
    parser_classes = [JSONParser, FormParser, MultiPartParser]

    def get_permissions(self):
        cls = AllowAny if self.action in {"list", "retrieve"} else IsAuthenticated
        return [cls()]

    def get_throttles(self):
        if self.action == "list" and catalog_benchmark_run(self.request):
            return []
        return super().get_throttles()

    def list(self, request):
        raw = request.query_params
        term = raw.get("q", "").strip()[:70]
        category = raw.get("category", "")
        category = category if category in Category.values else ""
        ordering = {
            "low": ("price", "-pk"),
            "high": ("-price", "-pk"),
            "recent": ("-created_at", "-pk"),
        }
        sort = raw.get("sort") if raw.get("sort") in ordering else "recent"
        page = raw.get("page", "1")[:8]
        no_cache = settings.MARKET_BENCHMARK and raw.get("cache") == "off"
        key = None
        cached = None
        generation = "initial"
        mode = "bypass" if no_cache else "miss"
        if not no_cache:
            try:
                token = repr((term, category, sort, page))
                bench_run = catalog_benchmark_run(request)
                if bench_run:
                    token = repr((token, bench_run))
                key = "catalog:v2:" + hashlib.sha256(token.encode()).hexdigest()
                cached_pair = cache.get_many([CATALOG_GENERATION, key])
                generation = cached_pair.get(CATALOG_GENERATION, "initial")
                entry = cached_pair.get(key)
                if entry and entry["generation"] == generation:
                    cached = entry["body"]
            except (RedisError, OSError):
                mode = "unavailable"
        if cached is not None:
            CACHE.labels("hit").inc()
            headers = {"X-Shiji-Cache": "hit"}
            if settings.MARKET_BENCHMARK:
                headers["X-Shiji-Catalog-Queries"] = "0"
            return Response(cached, headers=headers)
        queryset = Listing.objects.filter(state=Listing.State.ON_SALE).select_related("seller")
        if category:
            queryset = queryset.filter(category=category)
        if term:
            queryset = queryset.filter(Q(title__icontains=term) | Q(description__icontains=term))
        if settings.MARKET_BENCHMARK:
            queries = []

            def count(execute, sql, params, many, context):
                queries.append(1)
                return execute(sql, params, many, context)

            with connection.execute_wrapper(count):
                result = paged(queryset.order_by(*ordering[sort]), page, ListingData, size=9)
        else:
            result = paged(queryset.order_by(*ordering[sort]), page, ListingData, size=9)
        if key:
            try:
                cache.set(key, {"generation": generation, "body": result}, timeout=45)
            except (RedisError, OSError):
                mode = "unavailable"
        CACHE.labels(mode).inc()
        headers = {"X-Shiji-Cache": mode}
        if settings.MARKET_BENCHMARK:
            headers["X-Shiji-Catalog-Queries"] = str(len(queries))
        return Response(result, headers=headers)

    def retrieve(self, request, pk=None):
        item = get_object_or_404(Listing.objects.select_related("seller"), pk=pk)
        if item.state == Listing.State.OFFLINE and item.seller_id != request.user.pk:
            raise NotFound()
        return private(ListingData(item).data)

    def create(self, request):
        form = ListingForm(request.data, request.FILES or None)
        valid(form)
        listing = create_market_listing(form, request.user)
        return private(ListingData(listing).data, status=status.HTTP_201_CREATED)

    @extend_schema(responses=ListingPage)
    @action(detail=False)
    def mine(self, request):
        queryset = request.user.listings.exclude(demo_key__startswith="historical-").select_related("seller")
        return private(paged(queryset, request.query_params.get("page"), ListingData))

    @extend_schema(request=ReservationInput, responses={201: OrderSummary, 200: OrderSummary})
    @action(detail=True, methods=["post"])
    def reserve(self, request, pk=None):
        form = ReservationInput(data=request.data)
        form.is_valid(raise_exception=True)
        try:
            order, created = reserve_listing(listing_id=pk, buyer=request.user, **form.validated_data)
        except Listing.DoesNotExist:
            raise NotFound()
        except OrderConflict as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        return private(OrderSummary(order).data, status=201 if created else 200)

    @extend_schema(request=VisibilityInput, responses=ListingData)
    @action(detail=True, methods=["post"])
    def visibility(self, request, pk=None):
        item = get_object_or_404(request.user.listings, pk=pk)
        payload = VisibilityInput(data=request.data)
        payload.is_valid(raise_exception=True)
        values = payload.validated_data
        if not set_listing_visibility(
            listing_id=item.pk,
            seller=request.user,
            version=values["version"],
            show=values["action"] == "show",
        ):
            return Response({"detail": "商品状态有变化，请刷新后重试。"}, status=409)
        item.refresh_from_db()
        return private(ListingData(item).data)


class Orders(viewsets.GenericViewSet):
    lookup_value_converter = "int"
    serializer_class = OrderData

    def visible(self, request):
        return participating_orders(request.user).select_related(
            "listing", "listing__seller", "buyer", "payment"
        )

    @extend_schema(
        responses=OrderPage, parameters=[OpenApiParameter("role", str), OpenApiParameter("page", int)]
    )
    def list(self, request):
        queryset = self.visible(request).exclude(listing__demo_key__startswith="historical-")
        if request.query_params.get("role") == "buy":
            queryset = queryset.filter(buyer=request.user)
        elif request.query_params.get("role") == "sell":
            queryset = queryset.filter(listing__seller=request.user)
        return private(paged(queryset, request.query_params.get("page"), OrderSummary))

    def retrieve(self, request, pk=None):
        queryset = self.visible(request).prefetch_related(
            Prefetch("events", queryset=OrderEvent.objects.select_related("actor"))
        )
        return private(OrderData(get_object_or_404(queryset, pk=pk)).data)

    @extend_schema(request=TransitionInput, responses=OrderSummary)
    @action(detail=True, methods=["post"])
    def transition(self, request, pk=None):
        get_object_or_404(self.visible(request), pk=pk)
        form = TransitionInput(data=request.data)
        form.is_valid(raise_exception=True)
        try:
            order, _ = change_order(order_id=pk, actor=request.user, **form.validated_data)
        except PermissionError:
            raise PermissionDenied("当前账号无权操作此订单。")
        except OrderConflict as exc:
            return Response({"detail": str(exc)}, status=409)
        return private(OrderSummary(order).data)

    @extend_schema(request=None, responses={200: PaymentEnvelope, 201: PaymentEnvelope})
    @action(detail=True, methods=["post"])
    def payments(self, request, pk=None):
        order = get_object_or_404(self.visible(request), pk=pk)
        try:
            payment, created = start_payment(order, request.user)
        except PermissionError:
            raise PermissionDenied("仅买家可以发起支付。")
        except OrderConflict as exc:
            return private({"detail": str(exc)}, status=409)
        return private({"payment": PaymentData(payment).data}, status=201 if created else 200)

    @extend_schema(request=None, responses=OrderData)
    @action(detail=True, methods=["post"])
    def pay(self, request, pk=None):
        order = get_object_or_404(self.visible(request), pk=pk)
        try:
            order = simulate_success(order, request.user)
        except PermissionError:
            raise PermissionDenied("演示支付仅对买家开放。")
        except OrderConflict as exc:
            return private({"detail": str(exc)}, status=409)
        return private(OrderData(order).data)

    @extend_schema(request=NoteInput, responses={201: NoteData})
    @action(detail=True, methods=["post"])
    def notes(self, request, pk=None):
        get_object_or_404(self.visible(request), pk=pk)
        form = NoteInput(data=request.data)
        form.is_valid(raise_exception=True)
        try:
            note = add_order_note(order_id=pk, actor=request.user, **form.validated_data)
        except PermissionError:
            raise PermissionDenied()
        except OrderConflict as exc:
            return Response({"detail": str(exc)}, status=409)
        return private(NoteData(note).data, status=201)


@extend_schema(responses=WalletData)
@api_view(["GET"])
def wallet(request):
    rows = (
        Posting.objects.filter(account__code=wallet_code(request.user.pk))
        .select_related(
            "journal__order__listing",
        )
        .order_by("-journal__created_at", "-pk")[:20]
    )
    entries = [
        {
            "kind": item.journal.kind,
            "order_id": item.journal.order_id,
            "order_title": item.journal.order.listing.title,
            "delta": f"{item.amount if item.direction == Posting.Direction.CREDIT else -item.amount:+.2f}",
            "created_at": item.journal.created_at,
        }
        for item in rows
    ]
    return private({"balance": f"{wallet_balance(request.user.pk):.2f}", "entries": entries})


@extend_schema(responses=OpenApiTypes.OBJECT)
@api_view(["GET"])
@permission_classes([AllowAny])
def session(request):
    user = request.user
    return private(
        {
            "user": {"id": user.pk, "name": user.username} if user.is_authenticated else None,
            "demo": settings.DEMO_MODE,
            "categories": dict(Category.choices),
            "conditions": dict(Condition.choices),
            "order_hours": settings.ORDER_TTL_HOURS,
            "model": settings.SELL_MODEL_NAME,
        }
    )


@extend_schema(parameters=[PriceInput], responses=OpenApiTypes.OBJECT)
@api_view(["GET"])
@permission_classes([AllowAny])
def pricing(request):
    data = valid(PriceForm(request.query_params))
    result = estimate_price(
        title=data["title"],
        category=data["category"],
        condition=data["condition"],
        demo=data["sample"] == "demo",
    )
    quote = result["suggestion"]
    result["suggestion"] = f"{quote:.2f}" if quote is not None else None
    result["samples"] = [{**r, "price": f"{r['price']:.2f}"} for r in result["samples"]]
    result.update(days=PRICING_DAYS, minimum=PRICING_MIN, demo=data["sample"] == "demo")
    return Response(result)


def serialize_draft(draft):
    return {
        "id": draft.pk,
        "fields": draft.fields,
        "analysis": draft.analysis,
        "engine": draft.engine,
        "demo_samples": draft.demo_samples,
        "original": draft.original,
        "photo": f"/sell/{draft.pk}/photo/" if draft.image else None,
        "listing": draft.listing_id,
        "revisions": list(draft.revisions.values("turn", "instruction", "patch", "source", "created_at")),
    }


@extend_schema(methods=["GET"], operation_id="list_selling_drafts", responses=OpenApiTypes.OBJECT)
@extend_schema(
    methods=["POST"],
    operation_id="create_selling_draft",
    request=DraftInput,
    responses={201: OpenApiTypes.OBJECT, 429: OpenApiTypes.OBJECT},
)
@api_view(["GET", "POST"])
@parser_classes([JSONParser, FormParser, MultiPartParser])
@throttle_classes([MarketplaceThrottle, DraftCreateThrottle])
def drafts(request):
    if request.method == "GET":
        recent = request.user.selling_drafts.filter(listing__isnull=True).defer("image")[:8]
        return private(
            {
                "model_ready": model_ready(),
                "drafts": [
                    {"id": d.pk, "title": d.fields.get("title", ""), "created": d.created_at} for d in recent
                ],
            }
        )
    result = start_draft(request.user, *draft_payload(request))
    return private(serialize_draft(result), status=201)


def draft_payload(request):
    example = request.data.get("mode") == "example"
    if example:
        if not settings.DEMO_MODE:
            raise NotFound()
        text, photo = demo_example()
        demo = True
    else:
        data = valid(SellInputForm(request.data, request.FILES or None))
        text = data["description"]
        photo = data["photo"].read() if data.get("photo") else None
        demo = infer_demo(request.user, data["demo"])
    return text, photo, demo, example


class DraftStreamNegotiation(DefaultContentNegotiation):
    def get_accept_list(self, request):
        accepted = super().get_accept_list(request)
        if any(value.split(";", 1)[0].strip().lower() == "text/event-stream" for value in accepted):
            # The success response is streamed directly. Preflight errors use JSON.
            return ["application/json"]
        return accepted


class DraftStream(APIView):
    content_negotiation_class = DraftStreamNegotiation
    parser_classes = [JSONParser, FormParser, MultiPartParser]
    throttle_classes = [MarketplaceThrottle, DraftCreateThrottle]

    @extend_schema(operation_id="stream_selling_draft", request=DraftInput, responses={200: OpenApiTypes.STR})
    def post(self, request):
        payload = draft_payload(request)
        return stream_draft(request._request, request.user, payload)


@extend_schema(methods=["GET"], operation_id="get_selling_draft", responses=OpenApiTypes.OBJECT)
@extend_schema(
    methods=["POST"],
    operation_id="review_selling_draft",
    request=DraftReviewInput,
    responses=OpenApiTypes.OBJECT,
)
@api_view(["GET", "POST"])
def draft_detail(request, pk: int):
    draft = get_object_or_404(request.user.selling_drafts, pk=pk)
    if request.method == "GET" or draft.listing_id:
        return private(serialize_draft(draft))
    action_name = request.data.get("action")
    if action_name not in {"refresh", "publish"}:
        raise ValidationError({"action": "请选择重新查价或确认发布。"})
    form = SellReviewForm(request.data)
    valid(form)
    if action_name == "publish":
        product = publish_draft(request, pk, form)
        if not product:
            raise ValidationError(form.errors.get_json_data())
        return private({"id": pk, "listing": product.pk})
    fields = {key: form.cleaned_data[key] for key in ("title", "category", "condition", "description")}
    result = marketplace_checks(request.user, fields, draft.demo_samples)
    result["events"] = draft.analysis["events"][:1] + result["events"]
    request.user.selling_drafts.filter(pk=pk, listing__isnull=True).update(fields=fields, analysis=result)
    draft.refresh_from_db()
    return private(serialize_draft(draft))


@extend_schema(operation_id="revise_selling_draft", request=DraftRevisionInput, responses=OpenApiTypes.OBJECT)
@api_view(["POST"])
@throttle_classes([MarketplaceThrottle, DraftReviseThrottle])
def draft_revise(request, pk: int):
    form = DraftRevisionInput(data=request.data)
    form.is_valid(raise_exception=True)
    draft = revise_draft(request.user, pk, form.validated_data["instruction"])
    return private(serialize_draft(draft))


@extend_schema(responses=OpenApiTypes.OBJECT)
@api_view(["GET"])
@permission_classes([AllowAny])
@throttle_classes([])
def health(request):
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    try:
        cache.set("health:ping", "ok", timeout=10)
        redis_ok = bool(settings.REDIS_URL and cache.get("health:ping") == "ok")
    except (RedisError, OSError):
        redis_ok = False
    return Response(
        {
            "status": "ok",
            "database": connection.vendor,
            "cache": "redis" if redis_ok else "local-or-unavailable",
            "realtime": "websocket",
        }
    )
