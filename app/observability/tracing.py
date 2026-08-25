import time
import uuid


def create_trace_id() -> str:
    return f"trace-{uuid.uuid4().hex[:16]}"


class TraceRecorder:
    def __init__(self, trace_id: str | None = None):
        self.trace_id = trace_id or create_trace_id()
        self._started = time.perf_counter()
        self._events: list[dict] = []

    def event(self, name: str, status: str = "completed", **fields) -> None:
        self._events.append(
            {
                "name": name,
                "status": status,
                "duration_ms": round((time.perf_counter() - self._started) * 1000, 2),
                **fields,
            }
        )

    def finish(self) -> list[dict]:
        return list(self._events)
