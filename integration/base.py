"""Safe loading and calling of backend functions."""
from __future__ import annotations

import importlib
import re
import threading
from dataclasses import dataclass
from typing import Any, Callable

OK, UNAVAILABLE, ERROR, TIMEOUT = "ok", "unavailable", "error", "timeout"


@dataclass(frozen=True)
class Target:
    module: str | None = None
    function: str | None = None
    timeout: float = 120


@dataclass
class Result:
    kind: str
    data: Any = None
    message: str = ""

    @property
    def ok(self) -> bool:
        return self.kind == OK


_SECRET = re.compile(r"(?i)(sk-[\w-]{8,}|AIza[\w-]{20,}|bearer\s+[\w.-]{8,}|"
                     r"(api[_-]?key|token|password)\s*[=:]\s*\S+)")


def describe_error(exc: BaseException) -> str:
    text = _SECRET.sub("[redacted]", str(exc)).strip()
    return f"{type(exc).__name__}: {text[:300]}" if text else type(exc).__name__


def resolve(target: Target) -> tuple[Callable | None, str]:
    """Return (callable, '') or (None, reason)."""
    if not target.module or not target.function:
        return None, "Awaiting integration: no module/function configured."
    try:
        module = importlib.import_module(target.module)
    except ModuleNotFoundError as exc:
        missing = exc.name or ""
        if missing and (target.module == missing or target.module.startswith(missing + ".")):
            return None, f"Module '{target.module}' was not found."
        return None, f"Module '{target.module}' needs a missing dependency: '{missing}'."
    except (Exception, SystemExit) as exc:  # broken teammate code must not crash the app
        return None, f"Importing '{target.module}' failed. {describe_error(exc)}"
    function = getattr(module, target.function, None)
    if not callable(function):
        return None, (f"'{target.module}' has no function '{target.function}' "
                      "(was it renamed?).")
    return function, ""


def call(target: Target, *args: Any) -> Result:
    """Run a backend function with a time limit.

    A timed-out call cannot be killed in Python; its daemon thread is abandoned.
    """
    function, reason = resolve(target)
    if function is None:
        return Result(UNAVAILABLE, message=reason)
    box: dict[str, Any] = {}

    def worker() -> None:
        try:
            box["value"] = function(*args)
        except BaseException as exc:  # includes SystemExit raised by a backend
            box["error"] = exc

    thread = threading.Thread(target=worker, daemon=True)
    thread.start()
    thread.join(target.timeout)
    if thread.is_alive():
        return Result(TIMEOUT, message=f"The backend did not respond within {target.timeout:g} s.")
    if "error" in box:
        error = box["error"]
        if isinstance(error, NotImplementedError):
            return Result(UNAVAILABLE, message="The backend function is not implemented yet.")
        return Result(ERROR, message=describe_error(error))
    return Result(OK, data=box.get("value"))


def looks_mock(data: Any) -> bool:
    """True if a payload is tagged as sample data."""
    if isinstance(data, dict):
        return bool(data.get("is_mock")) or any(looks_mock(v) for v in data.values())
    if isinstance(data, (list, tuple)):
        return any(looks_mock(v) for v in data)
    return False


def guarded_call(target: Target, adapt: Callable[[Any], Any], *args: Any) -> Result:
    """call() plus output adaptation, refusing sample data in live mode."""
    result = call(target, *args)
    if not result.ok:
        return result
    try:
        data = adapt(result.data)
        mock = looks_mock(data)
    except Exception as exc:
        return Result(ERROR, message=f"Unexpected response format. {describe_error(exc)}")
    if mock:
        return Result(ERROR, message="The backend returned data tagged as sample/mock data; "
                                     "it is not accepted in live mode.")
    return Result(OK, data=data)
