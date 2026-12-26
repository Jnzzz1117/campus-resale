from django.conf import settings
from django.http import FileResponse, Http404
from django.views.decorators.csrf import ensure_csrf_cookie


@ensure_csrf_cookie
def frontend(request, route=""):
    index = settings.BASE_DIR / "static" / "spa" / "index.html"
    if not index.is_file():
        raise Http404("尚未构建 Vue 前端，请运行前端构建命令。")
    return FileResponse(index.open("rb"), content_type="text/html; charset=utf-8")
