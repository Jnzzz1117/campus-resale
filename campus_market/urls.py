from django.conf import settings
from django.conf.urls.static import static
from django.urls import include, path

from market.observability import metrics

urlpatterns = [
    path("metrics/", metrics, name="metrics"),
    path("api/v1/", include("market.api_urls")),
    path("", include("market.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
