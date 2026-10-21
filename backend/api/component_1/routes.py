"""Component 1 API routes (read-only). Mounted under /api/v1/component-1.

Both endpoints read the owned-channel c1.dashboard_* views through
Component1Service. Without C1_DASHBOARD_DB_URL they answer 200 with
`configured: false`; a database failure is a 503 with a generic message.
No model results are served: none exist yet.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request

from backend import errors
from backend.api.component_1 import schemas as sc
from backend.services.component_1.service import Component1Service, DashboardUnavailable

router = APIRouter(prefix="/api/v1/component-1", tags=["Component 1: Channel Growth Prediction"])

ERRORS = {503: {"model": sc.ErrorResponse,
                "description": "Component 1 data could not be read (`storage_unavailable`)."}}
UNAVAILABLE = "Component 1 data is temporarily unavailable. Try again later."


def service(request: Request) -> Component1Service:
    return request.app.state.component1


Service = Annotated[Component1Service, Depends(service)]


@router.get("/collection", response_model=sc.CollectionResponse, responses=ERRORS,
            summary="Nightly collection status for owned channels")
def get_collection(svc: Service):
    """Last run (times and status), the planned next run, owned channel and video totals, and
    owned-channel snapshot counts per collection day (last 60 days)."""
    try:
        return svc.collection()
    except DashboardUnavailable:
        return errors.error(503, "storage_unavailable", UNAVAILABLE)


@router.get("/channels", response_model=sc.ChannelsResponse, responses=ERRORS,
            summary="Owned channel portfolio with daily change and 60-day trend")
def get_channels(svc: Service):
    """Latest snapshot per owned channel, the change since its previous snapshot, and one point
    per Asia/Colombo day for the last 60 days."""
    try:
        return svc.channels()
    except DashboardUnavailable:
        return errors.error(503, "storage_unavailable", UNAVAILABLE)
