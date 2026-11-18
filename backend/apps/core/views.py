from django.db import connection
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def health(request):
    """Liveness/readiness probe. Deliberately reveals no version or config details."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        database = "ok"
    except Exception:  # noqa: BLE001 - any DB failure means "unavailable"
        database = "unavailable"
    status_code = 200 if database == "ok" else 503
    return Response({"status": "ok" if database == "ok" else "degraded", "database": database}, status=status_code)
