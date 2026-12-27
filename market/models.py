from django.conf import settings
from django.db import models
from django.db.models import Case, F, Q, When
from django.urls import reverse
from django.utils import timezone


class Category(models.TextChoices):
    BOOKS = "books", "教材书籍"
    ELECTRONICS = "electronics", "数码配件"
    DORM = "dorm", "宿舍生活"
    SPORTS = "sports", "运动户外"


class Condition(models.TextChoices):
    LIKE_NEW = "like_new", "近全新"
    GOOD = "good", "成色良好"
    FAIR = "fair", "有使用痕迹"


class Listing(models.Model):
    class State(models.TextChoices):
        ON_SALE = "on_sale", "在售"
        RESERVED = "reserved", "已预订"
        SOLD = "sold", "已售出"
        OFFLINE = "offline", "已下架"

    seller = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="listings")
    title = models.CharField("商品名称", max_length=70)
    description = models.TextField("商品描述", max_length=800)
    category = models.CharField("分类", choices=Category.choices, max_length=16)
    condition = models.CharField("成色", choices=Condition.choices, max_length=16)
    price = models.DecimalField("标价", max_digits=8, decimal_places=2)
    state = models.CharField(max_length=12, choices=State.choices, default=State.ON_SALE)
    version = models.PositiveIntegerField(default=1)
    photo = models.ImageField("照片", blank=True, upload_to="listings/%Y/%m/")
    image_slot = models.PositiveSmallIntegerField(null=True, editable=False)
    is_demo = models.BooleanField(default=False)
    demo_key = models.CharField(max_length=50, unique=True, null=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        indexes = [
            models.Index(fields=["state", "category", "-created_at"], name="listing_catalog_idx"),
            models.Index(fields=["category", "condition", "is_demo"], name="listing_pricing_idx"),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(price__gt=0), name="listing_price_positive"),
            models.CheckConstraint(
                condition=Q(state__in=["on_sale", "reserved", "sold", "offline"]), name="listing_valid_state"
            ),
        ]

    def get_absolute_url(self):
        return reverse("listing_detail", args=[self.pk])


class Order(models.Model):
    class State(models.TextChoices):
        RESERVED = "reserved", "待交接"
        COMPLETED = "completed", "已完成"
        CANCELLED = "cancelled", "已取消"

    listing = models.ForeignKey(Listing, on_delete=models.PROTECT, related_name="orders")
    buyer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="purchases")
    agreed_price = models.DecimalField(max_digits=8, decimal_places=2)
    state = models.CharField(max_length=12, choices=State.choices, default=State.RESERVED)
    created_at = models.DateTimeField(auto_now_add=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    active_listing_id = models.GeneratedField(
        expression=Case(When(state__in=["reserved", "completed"], then=F("listing_id")), default=None),
        output_field=models.BigIntegerField(),
        db_persist=False,
        unique=True,
        null=True,
    )

    class Meta:
        ordering = ["-created_at", "-pk"]
        indexes = [models.Index(fields=["state", "-closed_at"], name="order_pricing_idx")]
        constraints = [
            models.CheckConstraint(condition=Q(agreed_price__gt=0), name="order_price_positive"),
            models.CheckConstraint(
                condition=(
                    Q(state="reserved", closed_at__isnull=True)
                    | Q(state__in=["completed", "cancelled"], closed_at__isnull=False)
                ),
                name="order_state_matches_closed_at",
            ),
        ]

    def get_absolute_url(self):
        return reverse("order_detail", args=[self.pk])


class OrderEvent(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="events")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    state = models.CharField(max_length=12, choices=Order.State.choices)
    automated = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "pk"]


class OrderNote(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="notes")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    content = models.CharField(max_length=300)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "pk"]


class SellingDraft(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="selling_drafts"
    )
    original = models.TextField(blank=True)
    image = models.BinaryField(default=bytes, editable=False)
    fields = models.JSONField(default=dict)
    analysis = models.JSONField(default=dict)
    engine = models.CharField(max_length=16)
    demo_samples = models.BooleanField(default=False)
    example = models.BooleanField(default=False)
    listing = models.OneToOneField(
        Listing, null=True, blank=True, on_delete=models.PROTECT, related_name="selling_draft"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]


class SellRevision(models.Model):
    draft = models.ForeignKey(SellingDraft, on_delete=models.CASCADE, related_name="revisions")
    turn = models.PositiveSmallIntegerField()
    instruction = models.CharField(max_length=300)
    patch = models.JSONField(default=dict)
    fields_before = models.JSONField(default=dict)
    fields_after = models.JSONField(default=dict)
    source = models.CharField(max_length=16, default="model")
    checks = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["turn"]
        constraints = [models.UniqueConstraint(fields=("draft", "turn"), name="draft_revision_unique_turn")]


class LedgerAccount(models.Model):
    class Type(models.TextChoices):
        ASSET = "asset", "资产"
        LIABILITY = "liability", "负债"
        REVENUE = "revenue", "收入"

    code = models.CharField(max_length=64, unique=True)
    name = models.CharField(max_length=80)
    type = models.CharField(max_length=12, choices=Type.choices)
    balance = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(balance__gte=0), name="ledger_account_nonnegative"),
            models.CheckConstraint(
                condition=Q(type__in=["asset", "liability", "revenue"]), name="ledger_account_type"
            ),
        ]


class JournalEntry(models.Model):
    class Kind(models.TextChoices):
        PAYMENT = "payment", "付款"
        RELEASE = "release", "放款"
        REFUND = "refund", "退款"

    order = models.ForeignKey(Order, on_delete=models.PROTECT, related_name="journals")
    kind = models.CharField(max_length=12, choices=Kind.choices)
    amount = models.DecimalField(max_digits=8, decimal_places=2)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["order", "kind"], name="journal_one_kind_per_order"),
            models.CheckConstraint(condition=Q(amount__gt=0), name="journal_positive_amount"),
            models.CheckConstraint(
                condition=Q(kind__in=["payment", "release", "refund"]), name="journal_valid_kind"
            ),
        ]


class Posting(models.Model):
    class Direction(models.TextChoices):
        DEBIT = "debit", "借"
        CREDIT = "credit", "贷"

    journal = models.ForeignKey(JournalEntry, on_delete=models.CASCADE, related_name="postings")
    account = models.ForeignKey(LedgerAccount, on_delete=models.PROTECT, related_name="postings")
    direction = models.CharField(max_length=6, choices=Direction.choices)
    amount = models.DecimalField(max_digits=8, decimal_places=2)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name="posting_positive_amount"),
            models.CheckConstraint(
                condition=Q(direction__in=["debit", "credit"]), name="posting_valid_direction"
            ),
        ]


class Payment(models.Model):
    class State(models.TextChoices):
        PENDING = "pending", "待支付"
        HELD = "held", "平台担保中"
        RELEASED = "released", "已放款"
        REFUNDED = "refunded", "已退款"
        FAILED = "failed", "已关闭"

    order = models.OneToOneField(Order, on_delete=models.PROTECT, related_name="payment")
    amount = models.DecimalField(max_digits=8, decimal_places=2)
    state = models.CharField(max_length=12, choices=State.choices, default=State.PENDING)
    provider = models.CharField(max_length=16, default="mockpay")
    provider_ref = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(default=timezone.now)
    paid_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name="payment_positive_amount"),
            models.CheckConstraint(
                condition=(
                    Q(state="pending", paid_at__isnull=True, closed_at__isnull=True)
                    | Q(state="held", paid_at__isnull=False, closed_at__isnull=True)
                    | Q(state__in=["released", "refunded"], paid_at__isnull=False, closed_at__isnull=False)
                    | Q(state="failed", paid_at__isnull=True, closed_at__isnull=False)
                ),
                name="payment_state_matches_timestamps",
            ),
        ]


class WebhookEvent(models.Model):
    provider = models.CharField(max_length=16, default="mockpay")
    event_id = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(default=timezone.now)
    processed_at = models.DateTimeField(null=True, blank=True)
    outcome = models.CharField(max_length=24, blank=True)


class OutboxEvent(models.Model):
    topic = models.CharField(max_length=48)
    aggregate_type = models.CharField(max_length=24)
    aggregate_id = models.PositiveBigIntegerField()
    payload = models.JSONField()
    dedupe_key = models.CharField(max_length=96, unique=True)
    created_at = models.DateTimeField(default=timezone.now)
    published_at = models.DateTimeField(null=True, blank=True, db_index=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    last_error = models.CharField(max_length=500, blank=True)
    dead_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["published_at", "dead_at", "id"], name="outbox_pending_idx")]


class DailyMetrics(models.Model):
    date = models.DateField(unique=True)
    paid_count = models.PositiveIntegerField(default=0)
    paid_total = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    released_count = models.PositiveIntegerField(default=0)
    released_gmv = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    fee_total = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    refund_count = models.PositiveIntegerField(default=0)
    refund_total = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    updated_at = models.DateTimeField(auto_now=True)


class OutboxDelivery(models.Model):
    event = models.ForeignKey(OutboxEvent, on_delete=models.CASCADE, related_name="deliveries")
    consumer = models.CharField(max_length=48)
    delivered_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["event", "consumer"], name="outbox_one_delivery_per_consumer")
        ]
