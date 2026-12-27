from rest_framework import serializers

from .models import Category, Condition, Listing, Order, OrderEvent, OrderNote, Payment


class ListingData(serializers.ModelSerializer):
    seller = serializers.CharField(source="seller.username")
    seller_id = serializers.IntegerField()
    category_label = serializers.CharField(source="get_category_display")
    condition_label = serializers.CharField(source="get_condition_display")
    state_label = serializers.CharField(source="get_state_display")
    photo = serializers.ImageField(use_url=True)

    class Meta:
        model = Listing
        fields = (
            "id",
            "title",
            "description",
            "price",
            "seller",
            "seller_id",
            "category",
            "category_label",
            "condition",
            "condition_label",
            "state",
            "state_label",
            "photo",
            "image_slot",
            "version",
            "is_demo",
            "created_at",
        )
        read_only_fields = fields


class ListingInput(serializers.Serializer):
    title = serializers.CharField(max_length=70)
    description = serializers.CharField(max_length=800)
    category = serializers.ChoiceField(choices=Category.choices)
    condition = serializers.ChoiceField(choices=Condition.choices)
    price = serializers.DecimalField(max_digits=8, decimal_places=2)
    photo = serializers.ImageField(required=False)


class ReservationInput(serializers.Serializer):
    version = serializers.IntegerField(min_value=1, max_value=2**31 - 1)


class VisibilityInput(ReservationInput):
    action = serializers.ChoiceField(choices=("show", "hide"))


class OrderSummary(serializers.ModelSerializer):
    listing = serializers.CharField(source="listing.title")
    listing_id = serializers.IntegerField()
    buyer = serializers.CharField(source="buyer.username")
    buyer_id = serializers.IntegerField()
    seller = serializers.CharField(source="listing.seller.username")
    seller_id = serializers.IntegerField(source="listing.seller_id")
    state_label = serializers.CharField(source="get_state_display")

    class Meta:
        model = Order
        fields = (
            "id",
            "listing_id",
            "listing",
            "buyer",
            "buyer_id",
            "seller",
            "seller_id",
            "agreed_price",
            "state",
            "state_label",
            "created_at",
            "closed_at",
        )
        read_only_fields = fields


class EventData(serializers.ModelSerializer):
    label = serializers.CharField(source="get_state_display")
    actor = serializers.SerializerMethodField()

    def get_actor(self, event) -> str:
        return "系统 · 超时关单" if event.automated else event.actor.username

    class Meta:
        model = OrderEvent
        fields = ("id", "state", "label", "actor", "created_at")


class NoteData(serializers.ModelSerializer):
    author = serializers.CharField(source="author.username")
    author_id = serializers.IntegerField()

    class Meta:
        model = OrderNote
        fields = ("id", "author", "author_id", "content", "created_at")


class PaymentData(serializers.ModelSerializer):
    class Meta:
        model = Payment
        fields = ("state", "amount", "provider_ref", "paid_at", "closed_at")
        read_only_fields = fields


class PaymentEnvelope(serializers.Serializer):
    payment = PaymentData()


class OrderData(OrderSummary):
    payment = PaymentData(read_only=True, allow_null=True)
    events = EventData(many=True)
    notes = serializers.SerializerMethodField()

    def get_notes(self, order) -> list[dict]:
        notes = order.notes.select_related("author").order_by("-pk")[:100]
        return NoteData(list(notes)[::-1], many=True).data

    class Meta(OrderSummary.Meta):
        fields = (*OrderSummary.Meta.fields, "events", "notes", "payment")


class TransitionInput(serializers.Serializer):
    action = serializers.ChoiceField(choices=("complete", "cancel"))


class NoteInput(serializers.Serializer):
    content = serializers.CharField(max_length=300)


class PriceInput(serializers.Serializer):
    title = serializers.CharField(min_length=2, max_length=70)
    category = serializers.ChoiceField(choices=Category.choices)
    condition = serializers.ChoiceField(choices=Condition.choices)
    sample = serializers.ChoiceField(choices=("demo", "real"))


class DraftInput(serializers.Serializer):
    description = serializers.CharField(required=False, allow_blank=True, max_length=650)
    photo = serializers.ImageField(required=False)
    demo = serializers.BooleanField(required=False)
    mode = serializers.ChoiceField(choices=("example",), required=False)


class DraftReviewInput(ListingInput):
    action = serializers.ChoiceField(choices=("publish", "refresh"))
    allow_duplicate = serializers.BooleanField(required=False)


class ListingPage(serializers.Serializer):
    count = serializers.IntegerField()
    page = serializers.IntegerField()
    pages = serializers.IntegerField()
    results = ListingData(many=True)


class OrderPage(ListingPage):
    results = OrderSummary(many=True)


class WalletEntryData(serializers.Serializer):
    kind = serializers.CharField()
    order_id = serializers.IntegerField()
    order_title = serializers.CharField()
    delta = serializers.CharField()
    created_at = serializers.DateTimeField()


class WalletData(serializers.Serializer):
    balance = serializers.DecimalField(max_digits=18, decimal_places=2)
    entries = WalletEntryData(many=True)


class DraftRevisionInput(serializers.Serializer):
    instruction = serializers.CharField(max_length=300, trim_whitespace=True)
