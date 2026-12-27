from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from .payments import WebhookRejected, process_mockpay_event


@csrf_exempt
@require_POST
def webhook(request):
    try:
        status, result = process_mockpay_event(request.body, request.headers.get("X-MockPay-Signature", ""))
    except WebhookRejected as exc:
        return JsonResponse({"detail": str(exc)}, status=exc.status_code)
    return JsonResponse({"result": result}, status=status)
