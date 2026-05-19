"""
Service assertion utilities for SOLID-compliant business rule enforcement.

WHY this exists:
  Services must validate business rules (e.g., "record must exist before updating"),
  but services should not import FastAPI or know about HTTP status codes — that is
  the middleware/route layer's responsibility. This module bridges that gap.

  ServiceAssertionException is a plain Python exception that carries an HTTP status
  code as data. Services raise it; the ExceptionCatchingMiddleware in
  middleware/exceptions.py converts it to a structured JSON response. Services
  remain testable without any HTTP mocking.

DESIGN DECISION — why not use HTTPException directly in services:
  HTTPException couples business logic to FastAPI. Service methods may be called
  from CLI scripts, queue consumers, or scheduled jobs where no HTTP context exists.
  Keeping exceptions framework-agnostic preserves reusability.

USAGE PATTERN — in any service method:
  # Instead of: if not record: raise HTTPException(status_code=404, ...)
  ServiceAssertions.is_found(record, message="Account not found")

  # Semantic helpers map directly to appropriate HTTP status codes:
  #   is_found()      → 404  (resource missing)
  #   is_not_gone()   → 410  (resource permanently deleted)
  #   is_allowed()    → 428  (precondition not met / authorization failed)
  #   is_no_conflict()→ 428  (duplicate / uniqueness violation)
  #   is_successful() → 200  (wrapped callable that may raise)
"""
from typing import Callable


from app.core.helpers.logging_helpers import get_logger
log = get_logger(__name__)


class ServiceAssertionException(Exception):

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


class ServiceAssertions:

    @staticmethod
    def _raise_service_assertion_exception(
            value,
            message: str = None,
            print_message: Callable = None,
            ex: Exception = None,
            status_code: int = 400,
            log_error: bool = False,
    ):
        if log_error:
            if message:
                log.error(f"Service Exception: {message}")
            elif print_message:
                log.error(f"Service Exception: {print_message(value)}")
            else:
                log.error(f'Service Exception: thrown because of [{value}]')

        if ex:
            if message:
                raise ServiceAssertionException(message, status_code=status_code) from ex
            elif print_message:
                raise ServiceAssertionException(print_message(value), status_code=status_code) from ex
            else:
                raise ServiceAssertionException(f'A service assertion was thrown because of [{value}]', status_code=status_code) from ex
        else:
            if message:
                raise ServiceAssertionException(message, status_code=status_code)
            elif print_message:
                raise ServiceAssertionException(print_message(value), status_code=status_code)
            else:
                raise ServiceAssertionException(f'A service assertion was thrown because of [{value}]', status_code=status_code)

    @staticmethod
    def is_successful(value, evaluate: Callable, message: str = None, print_message: Callable = None, status_code: int = 200, log_error: bool = False):
        try:
            return evaluate(value) if value else None
        except Exception as e:
            ServiceAssertions._raise_service_assertion_exception(
                value=value,
                message=message if message else f'[{value}] is not Successful',
                print_message=print_message,
                ex=e,
                status_code=status_code,
                log_error=log_error
            )

    @staticmethod
    def is_false(value, message: str = None, print_message: Callable = None, status_code: int = 400, log_error: bool = False):
        if value:
            ServiceAssertions._raise_service_assertion_exception(
                value=value,
                message=message if message else f'[{value}] is not False',
                print_message=print_message,
                status_code=status_code,
                log_error=log_error
            )

    @staticmethod
    def is_true(value, message: str = None, print_message: Callable = None, status_code: int = 400, log_error: bool = False):
        if not value:
            ServiceAssertions._raise_service_assertion_exception(
                value=value,
                message=message if message else f'[{value}] is not True',
                print_message=print_message,
                status_code=status_code,
                log_error=log_error
            )

    @staticmethod
    def is_none(value, message: str = None, print_message: Callable = None, status_code: int = 400, log_error: bool = False):
        if value is not None:
            ServiceAssertions._raise_service_assertion_exception(
                value=value,
                message=message if message else f'[{value}] is not None',
                print_message=print_message,
                status_code=status_code,
                log_error=log_error
            )

    @staticmethod
    def is_not_none(value, message: str = None, print_message: Callable = None, status_code: int = 400, log_error: bool = False):
        if value is None:
            ServiceAssertions._raise_service_assertion_exception(
                value=value,
                message=message if message else f'[{value}] is None',
                print_message=print_message,
                status_code=status_code,
                log_error=log_error
            )

    @staticmethod
    def is_found(value, message: str = None, print_message: Callable = None, log_error: bool = False):
        if value is None:
            ServiceAssertions._raise_service_assertion_exception(
                value=value,
                message=message if message else f'[{value}] is not Found',
                print_message=print_message,
                status_code=404,
                log_error=log_error
            )

    @staticmethod
    def is_allowed(value, message: str = None, print_message: Callable = None, log_error: bool = False):
        if not value:
            ServiceAssertions._raise_service_assertion_exception(
                value=value,
                message=message if message else f'[{value}] is not Allowed',
                print_message=print_message,
                status_code=428,
                log_error=log_error
            )

    @staticmethod
    def is_acceptable(value, message: str = None, print_message: Callable = None, log_error: bool = False):
        if not value:
            ServiceAssertions._raise_service_assertion_exception(
                value=value,
                message=message if message else f'[{value}] is not Acceptable',
                print_message=print_message,
                status_code=428,
                log_error=log_error
            )

    @staticmethod
    def is_no_conflict(value, message: str = None, print_message: Callable = None, log_error: bool = False):
        if value:
            ServiceAssertions._raise_service_assertion_exception(
                value=value,
                message=message if message else f'[{value}] is in Conflict',
                print_message=print_message,
                status_code=428,
                log_error=log_error
            )

    @staticmethod
    def is_not_gone(value, message: str = None, print_message: Callable = None, log_error: bool = False):
        if value:
            ServiceAssertions._raise_service_assertion_exception(
                value=value,
                message=message if message else f'[{value}] is Gone',
                print_message=print_message,
                status_code=410,
                log_error=log_error
            )

    @staticmethod
    def is_satisfied(value, message: str = None, print_message: Callable = None, log_error: bool = False):
        if not value:
            ServiceAssertions._raise_service_assertion_exception(
                value=value,
                message=message if message else f'[{value}] is not Satisfied',
                print_message=print_message,
                status_code=428,
                log_error=log_error
            )

    @staticmethod
    def is_in_range(value, message: str = None, print_message: Callable = None, log_error: bool = False):
        if not value:
            ServiceAssertions._raise_service_assertion_exception(
                value=value,
                message=message if message else f'[{value}] is not In Range',
                print_message=print_message,
                status_code=428,
                log_error=log_error
            )

    @staticmethod
    def is_as_expected(value, message: str = None, print_message: Callable = None, log_error: bool = False):
        if not value:
            ServiceAssertions._raise_service_assertion_exception(
                value=value,
                message=message if message else f'[{value}] is not As Expected',
                print_message=print_message,
                status_code=428,
                log_error=log_error
            )

    @staticmethod
    def is_dependent(value, message: str = None, print_message: Callable = None, log_error: bool = False):
        if not value:
            ServiceAssertions._raise_service_assertion_exception(
                value=value,
                message=message if message else f'[{value}] dependency is unsatisfied',
                print_message=print_message,
                status_code=428,
                log_error=log_error
            )
