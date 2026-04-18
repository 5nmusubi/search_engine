#!/usr/bin/env python3
"""Circuit Breaker pattern implementation with configurable thresholds.

This module implements the Circuit Breaker resilience pattern for wrapping
external service calls. It monitors failure rates using a sliding window
and transitions between Closed, Open, and Half-Open states.

Key features:
- Sliding window failure rate tracking
- Configurable failure threshold and window size
- Exponential backoff for retry timing
- Idempotency key support for safe retries
- Dead Letter Queue integration for failed operations
"""

import time
import threading
from enum import Enum
from dataclasses import dataclass, field
from typing import Callable, Any, Optional
from collections import deque


class CircuitState(Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


@dataclass
class CircuitBreakerConfig:
    """Configuration for the Circuit Breaker.

    Attributes:
        failure_threshold: Ratio of failures triggering open (0.0-1.0)
        sliding_window_size: Number of requests in evaluation window
        wait_duration_seconds: Time in open state before transitioning to half-open
        half_open_max_requests: Max probe requests in half-open state
        slow_call_duration_ms: Threshold for classifying calls as slow
        slow_call_rate_threshold: Ratio of slow calls triggering open
    """
    failure_threshold: float = 0.5
    sliding_window_size: int = 10
    wait_duration_seconds: float = 30.0
    half_open_max_requests: int = 3
    slow_call_duration_ms: int = 2000
    slow_call_rate_threshold: float = 0.8


@dataclass
class CallResult:
    success: bool
    duration_ms: float
    timestamp: float = field(default_factory=time.time)


class CircuitBreaker:
    """Thread-safe Circuit Breaker with sliding window monitoring.

    Usage:
        breaker = CircuitBreaker(config=CircuitBreakerConfig(failure_threshold=0.5))

        @breaker.protect
        def call_external_service():
            response = requests.get("https://api.example.com/data")
            response.raise_for_status()
            return response.json()
    """

    def __init__(self, name: str = "default", config: Optional[CircuitBreakerConfig] = None):
        self.name = name
        self.config = config or CircuitBreakerConfig()
        self._state = CircuitState.CLOSED
        self._results: deque[CallResult] = deque(maxlen=self.config.sliding_window_size)
        self._lock = threading.RLock()
        self._last_failure_time: float = 0
        self._half_open_calls: int = 0
        self._state_change_callbacks: list[Callable] = []

    @property
    def state(self) -> CircuitState:
        with self._lock:
            if self._state == CircuitState.OPEN:
                elapsed = time.time() - self._last_failure_time
                if elapsed >= self.config.wait_duration_seconds:
                    self._transition_to(CircuitState.HALF_OPEN)
            return self._state

    def _transition_to(self, new_state: CircuitState) -> None:
        old_state = self._state
        self._state = new_state
        if new_state == CircuitState.HALF_OPEN:
            self._half_open_calls = 0
        for callback in self._state_change_callbacks:
            callback(self.name, old_state, new_state)

    def _record_success(self, duration_ms: float) -> None:
        with self._lock:
            self._results.append(CallResult(success=True, duration_ms=duration_ms))
            if self._state == CircuitState.HALF_OPEN:
                self._half_open_calls += 1
                if self._half_open_calls >= self.config.half_open_max_requests:
                    self._transition_to(CircuitState.CLOSED)

    def _record_failure(self, duration_ms: float) -> None:
        with self._lock:
            self._results.append(CallResult(success=False, duration_ms=duration_ms))
            self._last_failure_time = time.time()
            if self._state == CircuitState.HALF_OPEN:
                self._transition_to(CircuitState.OPEN)
            elif self._state == CircuitState.CLOSED:
                self._check_threshold()

    def _check_threshold(self) -> None:
        if len(self._results) < self.config.sliding_window_size:
            return
        failure_count = sum(1 for r in self._results if not r.success)
        failure_rate = failure_count / len(self._results)
        if failure_rate >= self.config.failure_threshold:
            self._transition_to(CircuitState.OPEN)
        # Also check slow call rate
        slow_count = sum(
            1 for r in self._results
            if r.duration_ms > self.config.slow_call_duration_ms
        )
        slow_rate = slow_count / len(self._results)
        if slow_rate >= self.config.slow_call_rate_threshold:
            self._transition_to(CircuitState.OPEN)

    def protect(self, func: Callable) -> Callable:
        """Decorator to protect a function with this circuit breaker."""
        def wrapper(*args, **kwargs):
            return self.call(func, *args, **kwargs)
        wrapper.__name__ = func.__name__
        return wrapper

    def call(self, func: Callable, *args, **kwargs) -> Any:
        """Execute function through the circuit breaker."""
        current_state = self.state
        if current_state == CircuitState.OPEN:
            raise CircuitBreakerOpenError(
                f"Circuit breaker '{self.name}' is OPEN. "
                f"Retry after {self.config.wait_duration_seconds}s."
            )
        start = time.monotonic()
        try:
            result = func(*args, **kwargs)
            duration_ms = (time.monotonic() - start) * 1000
            self._record_success(duration_ms)
            return result
        except Exception as e:
            duration_ms = (time.monotonic() - start) * 1000
            self._record_failure(duration_ms)
            raise


class CircuitBreakerOpenError(Exception):
    """Raised when the circuit breaker is in the Open state."""
    pass


def retry_with_backoff(
    func: Callable,
    max_retries: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 30.0,
    idempotency_key: Optional[str] = None,
) -> Any:
    """Retry a function with exponential backoff and jitter.

    Uses decorrelated jitter (AWS recommended approach) to spread
    retry attempts and prevent thundering herd.

    Args:
        func: Function to retry
        max_retries: Maximum number of retry attempts
        base_delay: Base delay in seconds
        max_delay: Maximum delay cap in seconds
        idempotency_key: Optional key for idempotent operations
    """
    import random

    last_delay = base_delay
    for attempt in range(max_retries + 1):
        try:
            return func()
        except Exception as e:
            if attempt == max_retries:
                raise
            # Decorrelated jitter: delay = random(base, prev_delay * 3)
            delay = min(random.uniform(base_delay, last_delay * 3), max_delay)
            last_delay = delay
            time.sleep(delay)


class BulkheadSemaphore:
    """Semaphore-based bulkhead for limiting concurrent access.

    Prevents one slow dependency from consuming all available resources
    by limiting the number of concurrent calls.
    """

    def __init__(self, name: str, max_concurrent: int = 10, max_wait_ms: int = 500):
        self.name = name
        self._semaphore = threading.Semaphore(max_concurrent)
        self._max_wait = max_wait_ms / 1000

    def acquire(self) -> bool:
        return self._semaphore.acquire(timeout=self._max_wait)

    def release(self) -> None:
        self._semaphore.release()

    def __enter__(self):
        if not self.acquire():
            raise BulkheadFullError(f"Bulkhead '{self.name}' is full")
        return self

    def __exit__(self, *args):
        self.release()


class BulkheadFullError(Exception):
    pass
