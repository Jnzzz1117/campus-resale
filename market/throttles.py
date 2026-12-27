"""Cache-backed DRF limits for general traffic and model-backed drafts."""

from redis.exceptions import RedisError
from rest_framework.exceptions import APIException
from rest_framework.throttling import UserRateThrottle


class DraftLimitUnavailable(APIException):
    status_code = 503
    default_detail = "暂时无法校验帮卖额度，请稍后再创建草稿。"


class MarketplaceThrottle(UserRateThrottle):
    def allow_request(self, request, view):
        try:
            return super().allow_request(request, view)
        except (RedisError, OSError):
            return True  # Browsing and ordinary marketplace operations can continue.


class DraftCreateThrottle(UserRateThrottle):
    scope = "seller_draft_create"

    def allow_request(self, request, view):
        if request.method != "POST":
            return True
        try:
            return super().allow_request(request, view)
        except (RedisError, OSError) as exc:
            raise DraftLimitUnavailable from exc


class DraftReviseThrottle(DraftCreateThrottle):
    scope = "seller_revise"
