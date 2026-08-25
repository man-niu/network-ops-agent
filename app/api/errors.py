from fastapi import Request
from fastapi.responses import JSONResponse

from app.observability.tracing import create_trace_id


class ApiError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 400, trace_id: str | None = None):
        self.code = code
        self.message = message
        self.status_code = status_code
        self.trace_id = trace_id or create_trace_id()


async def api_error_handler(_: Request, exc: ApiError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": exc.code, "message": exc.message, "trace_id": exc.trace_id}},
    )
