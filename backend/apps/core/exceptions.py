"""
Consistent API errors.

Django's own ValidationError (raised by models and services) becomes a 400,
database integrity conflicts become a 409, and everything keeps DRF's
``{"detail": ...}`` / ``{"field": [...]}`` shape. Unexpected errors are never
echoed to the client.
"""
import logging

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import DataError, IntegrityError
from django.db.models import ProtectedError
from rest_framework import status
from rest_framework.exceptions import ValidationError as DRFValidationError
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

logger = logging.getLogger("imboni.api")


def api_exception_handler(exc, context):
    if isinstance(exc, DjangoValidationError):
        detail = exc.message_dict if hasattr(exc, "error_dict") else {"detail": exc.messages}
        if "__all__" in detail:
            detail["detail"] = detail.pop("__all__")
        exc = DRFValidationError(detail=detail)
    elif isinstance(exc, ProtectedError):
        return Response({"detail": "This record is referenced by other records and cannot be removed."},
                        status=status.HTTP_409_CONFLICT)
    elif isinstance(exc, DataError):
        # e.g. NUL bytes or out-of-range values that reached the database
        logger.warning("Rejected invalid data in %s: %s", context.get("view"), type(exc).__name__)
        return Response({"detail": "The request contains invalid characters or values."},
                        status=status.HTTP_400_BAD_REQUEST)
    elif isinstance(exc, IntegrityError):
        logger.warning("Integrity conflict in %s: %s", context.get("view"), exc)
        return Response({"detail": "This change conflicts with existing records."}, status=status.HTTP_409_CONFLICT)
    return drf_exception_handler(exc, context)
