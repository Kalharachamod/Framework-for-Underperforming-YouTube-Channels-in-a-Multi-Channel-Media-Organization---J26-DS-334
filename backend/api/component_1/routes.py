"""Component 1 API routes (read-only). Mounted under /api/v1/component-1.

/collection and /channels read the owned-channel c1.dashboard_* views through
Component1Service. Without C1_DASHBOARD_DB_URL they answer 200 with
`configured: false`; a database failure is a 503 with a generic message.

/predictions* serve the exported results of the final run (PredictionStore): files
only, no database. /predictions/plan also needs the optional xgboost package.
/holdout serves the exported holdout test the same way, without xgboost, and /predictions/run5 the
exported run 5 (text-style features, an added experiment beside run 4).
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request

from backend import errors
from backend.api.component_1 import schemas as sc
from backend.services.component_1.predictions import (
    InvalidPlan,
    NotExported,
    PlanUnavailable,
    PredictionStore,
    PredictionsUnavailable,
    UnknownChannel,
)
from backend.services.component_1.service import Component1Service, DashboardUnavailable

router = APIRouter(prefix="/api/v1/component-1", tags=["Component 1: Channel Growth Prediction"])

ERRORS = {503: {"model": sc.ErrorResponse,
                "description": "Component 1 data could not be read (`storage_unavailable`)."}}
UNAVAILABLE = "Component 1 data is temporarily unavailable. Try again later."
PREDICTION_ERRORS = {
    404: {"model": sc.ErrorResponse, "description": "The channel has no predictions (`not_found`)."},
    503: {"model": sc.ErrorResponse, "description": "The exported files cannot be read, or xgboost is not installed "
                                                    "(`storage_unavailable`)."},
}
PREDICTIONS_UNAVAILABLE = "The Component 1 predictions could not be read on this server."


def service(request: Request) -> Component1Service:
    return request.app.state.component1


Service = Annotated[Component1Service, Depends(service)]

_store = PredictionStore()  # reads its files at first use


def predictions() -> PredictionStore:
    return _store


Predictions = Annotated[PredictionStore, Depends(predictions)]
ChannelId = Annotated[str, Query(min_length=1, max_length=64)]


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


@router.get("/predictions", response_model=sc.PredictionsResponse, responses=PREDICTION_ERRORS,
            summary="Saved results of the final run, and the options of Plan a video")
def get_predictions(store: Predictions):
    """Summary metrics, SHAP importance, how often each range of probabilities came true, and the channels."""
    try:
        return store.overview()
    except PredictionsUnavailable:
        return errors.error(503, "storage_unavailable", PREDICTIONS_UNAVAILABLE)


@router.get("/predictions/videos", response_model=sc.PredictedVideosResponse, responses=PREDICTION_ERRORS,
            summary="Test videos of one channel with probability, result and top reasons")
def get_predicted_videos(store: Predictions, channel_id: ChannelId):
    try:
        return store.videos(channel_id)
    except UnknownChannel as exc:
        return errors.error(404, "not_found", str(exc))
    except PredictionsUnavailable:
        return errors.error(503, "storage_unavailable", PREDICTIONS_UNAVAILABLE)


@router.get("/predictions/opportunities", response_model=sc.OpportunitiesResponse, responses=PREDICTION_ERRORS,
            summary="Best planned videos of one channel from a fixed grid")
def get_opportunities(store: Predictions, channel_id: ChannelId):
    """Scored in the export, so this does not need xgboost. Patterns in past videos, not proof of cause."""
    try:
        return store.opportunities(channel_id)
    except UnknownChannel as exc:
        return errors.error(404, "not_found", str(exc))
    except PredictionsUnavailable:
        return errors.error(503, "storage_unavailable", PREDICTIONS_UNAVAILABLE)


HOLDOUT_ERRORS = {
    404: {"model": sc.ErrorResponse, "description": "The export has no holdout test results (`not_found`)."},
    503: {"model": sc.ErrorResponse, "description": "The exported files cannot be read (`storage_unavailable`)."},
}


@router.get("/holdout", response_model=sc.HoldoutResponse, responses=HOLDOUT_ERRORS,
            summary="Holdout test on unseen channels (Refinement 3), aggregate and anonymized")
def get_holdout(store: Predictions):
    """The saved run 4 models on channels they never saw, scored once with rules fixed beforehand: the primary metric
    with its interval, the comparison with traditional pooling, the two rules, the classes and one row per channel by
    number. Saved results; nothing is computed here."""
    try:
        return store.holdout()
    except NotExported as exc:
        return errors.error(404, "not_found", str(exc))
    except PredictionsUnavailable:
        return errors.error(503, "storage_unavailable", PREDICTIONS_UNAVAILABLE)


RUN5_ERRORS = {
    404: {"model": sc.ErrorResponse, "description": "The export has no run 5 results (`not_found`)."},
    503: {"model": sc.ErrorResponse, "description": "The exported files cannot be read (`storage_unavailable`)."},
}


@router.get("/predictions/run5", response_model=sc.Run5Response, responses=RUN5_ERRORS,
            summary="Run 5 (text-style features), an added experiment beside the run 4 results")
def get_run5(store: Predictions):
    """Run 4 with 20 text-style features of the title, description and tags added: the pre-registered comparison with
    run 4, three strategies beside run 4, the SHAP share of the text columns and both warnings (the test week is
    reused; upload-day text is assumed). Saved results; every other answer stays run 4. No XGBoost needed."""
    try:
        return store.run5()
    except NotExported as exc:
        return errors.error(404, "not_found", str(exc))
    except PredictionsUnavailable:
        return errors.error(503, "storage_unavailable", PREDICTIONS_UNAVAILABLE)


@router.get("/predictions/plan", response_model=sc.PlanResponse, responses=PREDICTION_ERRORS,
            summary="Estimate for one planned video of a channel")
def get_plan(store: Predictions, channel_id: ChannelId,
             duration_seconds: Annotated[int, Query(ge=1, le=43_200)],
             category_id: Annotated[str, Query(pattern=r"^\d{1,3}$")],
             publish_weekday: Annotated[int, Query(ge=0, le=6, description="0 = Monday, Asia/Colombo")],
             publish_hour: Annotated[int, Query(ge=0, le=23, description="Asia/Colombo")],
             days_since_previous_upload: Annotated[float | None, Query(
                 ge=0, le=365, description="the channel's typical gap if left out")] = None):
    """The channel's saved model on the user's choices and the channel's state at the data freeze. The counts
    of earlier videos are capped at the channel's training maximum. `improvement` holds up to 3 changes inside the
    channel's usual range that reach the threshold (the rules of Refinement 1): the model's what-if, not a
    guarantee. Nothing is stored."""
    try:
        return store.plan(channel_id, duration_seconds, category_id, publish_weekday, publish_hour,
                          days_since_previous_upload)
    except UnknownChannel as exc:
        return errors.error(404, "not_found", str(exc))
    except InvalidPlan as exc:
        return errors.error(422, "invalid_parameter", str(exc))
    except PlanUnavailable as exc:
        return errors.error(503, "storage_unavailable", str(exc))
    except PredictionsUnavailable:
        return errors.error(503, "storage_unavailable", PREDICTIONS_UNAVAILABLE)
