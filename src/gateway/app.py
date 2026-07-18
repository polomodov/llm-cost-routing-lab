"""HTTP surface. Deliberately thin -- the decisions live in gateway.service.

The endpoint is a plain ``def``, not ``async def``. FastAPI runs it in a
threadpool, so the blocking SQLite ledger arriving in stage 3 cannot stall the
event loop. Making this endpoint async and then calling blocking code from it is
the standard way to get a gateway that mysteriously stops serving under load.
"""

from __future__ import annotations

from fastapi import Depends, FastAPI

from gateway.models import GenerateRequest, GenerateResponse
from gateway.service import Gateway

app = FastAPI(
    title="LLM Cost & Routing Lab",
    description="An executable lab, not a production gateway. Auth is a stub.",
    version="0.1.0",
)

_gateway = Gateway()


def get_gateway() -> Gateway:
    """Dependency seam so tests and the demo can supply their own providers."""
    return _gateway


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/v1/generate", response_model=GenerateResponse)
def generate(
    request: GenerateRequest,
    gateway: Gateway = Depends(get_gateway),
) -> GenerateResponse:
    """Domain outcomes come back as HTTP 200 with a ``status`` field.

    Only protocol errors use HTTP status codes; see
    ``docs/adr/0002-http-semantics.md``. A budget exhaustion is not a 500, and a
    provider timeout is not a 504 -- both are answers, and the caller has to be
    able to tell them apart from a malformed request.
    """
    return gateway.generate(request)
