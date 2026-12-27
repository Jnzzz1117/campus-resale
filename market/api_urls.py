from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView
from rest_framework.routers import SimpleRouter

from . import api, payment_views

router = SimpleRouter(use_regex_path=False)
router.register("listings", api.Listings, basename="api-listing")
router.register("orders", api.Orders, basename="api-order")

urlpatterns = [
    path("", include(router.urls)),
    path("session/", api.session),
    path("pricing/", api.pricing),
    path("wallet/", api.wallet),
    path("seller/drafts/", api.drafts),
    path("seller/drafts/stream/", api.DraftStream.as_view(), name="seller-draft-stream"),
    path("seller/drafts/<int:pk>/", api.draft_detail),
    path("seller/drafts/<int:pk>/revise/", api.draft_revise, name="seller-draft-revise"),
    path("payments/mockpay/webhook/", payment_views.webhook),
    path("health/", api.health),
    path("schema/", SpectacularAPIView.as_view(permission_classes=[]), name="schema"),
]
