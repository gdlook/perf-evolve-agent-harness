import time
from typing import Callable, Iterable, Optional, TypeVar

T = TypeVar("T")

TRANSIENT_ERRORS = (TimeoutError, ConnectionError)


def classify_error(exc: BaseException) -> str:
    if isinstance(exc, TRANSIENT_ERRORS):
        return "TRANSIENT"
    name = type(exc).__name__.lower()
    text = str(exc).lower()
    if "timeout" in name or "timeout" in text or "429" in text:
        return "TRANSIENT"
    return "FATAL"


class RetryPolicy:
    def __init__(self, max_attempts: int = 3, backoff_s: Iterable[float] = (2, 8, 30)):
        self.max_attempts = max_attempts
        self.backoff_s = list(backoff_s)

    def run(self, fn: Callable[[], T], error_class: Optional[str] = None) -> T:
        attempt = 0
        while True:
            attempt += 1
            try:
                return fn()
            except Exception as exc:
                klass = error_class or classify_error(exc)
                if klass == "RESULT_UNKNOWN":
                    raise
                if klass != "TRANSIENT" or attempt >= self.max_attempts:
                    raise
                delay = self.backoff_s[min(attempt - 1, len(self.backoff_s) - 1)]
                if delay:
                    time.sleep(delay)
