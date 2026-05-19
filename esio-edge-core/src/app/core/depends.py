"""Core infrastructure DI - minimal for edge (no Redis, no AWS)."""
from functools import cache
from app.core.config import get_settings
from app.core.helpers.logging_helpers import get_logger

log = get_logger(__name__)

# No Redis or AWS needed for the edge core service
# Infrastructure singletons added here as needed
