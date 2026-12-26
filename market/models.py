from django.conf import settings
from django.db import models
from django.db.models import Case, F, Q, When
from django.urls import reverse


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

    seller = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                               related_name="listings")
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
            models.CheckConstraint(condition=Q(state__in=["on_sale", "reserved", "sold", "offline"]),
                                   name="listing_valid_state"),
        ]

    def get_absolute_url(self):
        return reverse("listing_detail", args=[self.pk])


class Order(models.Model):
    class State(models.TextChoices):
        RESERVED = "reserved", "待交接"
        COMPLETED = "completed", "已完成"
        CANCELLED = "cancelled", "已取消"

    listing = models.ForeignKey(Listing, on_delete=models.PROTECT, related_name="orders")
    buyer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                              related_name="purchases")
    agreed_price = models.DecimalField(max_digits=8, decimal_places=2)
    state = models.CharField(max_length=12, choices=State.choices, default=State.RESERVED)
    created_at = models.DateTimeField(auto_now_add=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    active_listing_id = models.GeneratedField(
        expression=Case(When(state__in=["reserved", "completed"], then=F("listing_id")), default=None),
        output_field=models.BigIntegerField(), db_persist=False, unique=True, null=True,
    )

    class Meta:
        ordering = ["-created_at", "-pk"]
        indexes = [models.Index(fields=["state", "-closed_at"], name="order_pricing_idx")]
        constraints = [
            models.CheckConstraint(condition=Q(agreed_price__gt=0), name="order_price_positive"),
            models.CheckConstraint(
                condition=(Q(state="reserved", closed_at__isnull=True)
                           | Q(state__in=["completed", "cancelled"], closed_at__isnull=False)),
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
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                              related_name="selling_drafts")
    original = models.TextField(blank=True)
    image = models.BinaryField(default=bytes, editable=False)
    fields = models.JSONField(default=dict)
    analysis = models.JSONField(default=dict)
    engine = models.CharField(max_length=16)
    demo_samples = models.BooleanField(default=False)
    example = models.BooleanField(default=False)
    listing = models.OneToOneField(Listing, null=True, blank=True, on_delete=models.PROTECT,
                                   related_name="selling_draft")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
