"""Risk report endpoints (TRD §20.2): API key or signed-in user."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Query, Request, Response, status

from app.core.errors import ErrorCode, ProblemError
from app.modules.access.router import require_scope
from app.modules.access.service import Principal
from app.modules.reports.schemas import RiskReportIn
from app.modules.reports.service import ReportService

router = APIRouter(prefix="/api/v1", tags=["reports"])


def get_reports(request: Request) -> ReportService:
    service: ReportService = request.app.state.reports
    return service


Reports = Annotated[ReportService, Depends(get_reports)]
Writer = Annotated[Principal, Depends(require_scope("reports:write"))]
Reader = Annotated[Principal, Depends(require_scope("reports:read"))]


@router.post("/risk-report", status_code=status.HTTP_201_CREATED)
async def create_report(
    body: RiskReportIn,
    principal: Writer,
    reports: Reports,
    response: Response,
    idempotency_key: Annotated[str | None, Header(max_length=255)] = None,
) -> dict[str, Any]:
    data, replayed = await reports.create(principal, body, idempotency_key)
    if replayed:
        response.headers["Idempotent-Replayed"] = "true"
    return {"status": "success", "data": data}


@router.get("/risk-report/{report_id}")
async def get_report(report_id: str, principal: Reader, reports: Reports) -> dict[str, Any]:
    if not report_id.startswith("rpt_"):
        raise ProblemError(ErrorCode.NOT_FOUND, "No such report in this organization.")
    return {"status": "success", "data": await reports.get(principal, report_id)}


@router.get("/risk-reports")
async def list_reports(
    principal: Reader,
    reports: Reports,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    cursor: str | None = None,
    crop_type: str | None = None,
    client_reference: Annotated[str | None, Query(max_length=64)] = None,
) -> dict[str, Any]:
    items, next_cursor = await reports.list(
        principal,
        limit=limit,
        cursor=cursor,
        crop_type=crop_type,
        client_reference=client_reference,
    )
    return {"status": "success", "data": items, "next_cursor": next_cursor}
