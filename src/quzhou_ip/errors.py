"""Shared domain exception types with zero internal package dependencies."""
from __future__ import annotations


class ServiceError(RuntimeError):
    """Only safe, static messages may be exposed through public API/job endpoints."""
