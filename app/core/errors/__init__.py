"""Core errors — API error class, handler and standardized messages"""
from app.core.errors.handlers import (
    APIError,
    DatabaseError,
    ServiceError,
    handle_api_error,
    handle_database_error,
    handle_http_exception,
    handle_service_error,
    handle_unhandled_exception,
)
from app.core.errors.messages import ERROR_MESSAGES

__all__ = [
    "APIError",
    "DatabaseError",
    "ServiceError",
    "handle_api_error",
    "handle_database_error",
    "handle_http_exception",
    "handle_service_error",
    "handle_unhandled_exception",
    "ERROR_MESSAGES",
]
