"""Run the regression suite without mutating the running demo's Redis."""

from django.test import override_settings
from django.test.runner import DiscoverRunner


class MarketplaceTestRunner(DiscoverRunner):
    def setup_test_environment(self, **kwargs):
        super().setup_test_environment(**kwargs)
        self.runtime_settings = override_settings(
            CACHES={
                "default": {
                    "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
                    "LOCATION": "shiji-tests",
                }
            },
            CHANNEL_LAYERS={"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}},
            # Existing regression cases also exercise the classic landing page.
            MARKET_USE_SPA=False,
            MARKET_BENCHMARK=False,
            SELL_TOOL_CALLING=False,
        )
        self.runtime_settings.enable()

    def teardown_test_environment(self, **kwargs):
        try:
            self.runtime_settings.disable()
        finally:
            super().teardown_test_environment(**kwargs)
