from __future__ import annotations

import hmac

from fastapi import Depends, FastAPI, Header, HTTPException, Path
from fastapi.responses import JSONResponse

from . import config, nts, service
from .models import BatchRequest, BatchResponse, BusinessStatus, Error

DESCRIPTION = """
대한민국 사업자등록번호의 **휴·폐업/과세유형 상태**를 국세청 공식 데이터로 조회합니다.

* 거래·결제·온보딩 전에 한국 공급사/셀러가 현재 영업 중인지 확인하는 용도
* 응답마다 `evidence_id`와 `checked_at`을 제공 (감사 증빙용)
* 국세청 데이터는 약 30분 주기로 갱신되며 신규 개업자는 반영까지 1~2일 걸릴 수 있음

**면책:** 본 API는 공식 증명서가 아닙니다. 법적 판단의 유일한 근거로 사용하지 마세요.
"""

app = FastAPI(
    title="Korea Business Status Verification API",
    version="0.1.0",
    description=DESCRIPTION,
)


def require_proxy_secret(
    x_rapidapi_proxy_secret: str | None = Header(default=None),
) -> None:
    """RAPIDAPI_PROXY_SECRET이 설정된 경우 RapidAPI 경유 요청만 허용."""
    if not config.PROXY_SECRET:
        return
    if not x_rapidapi_proxy_secret or not hmac.compare_digest(
        x_rapidapi_proxy_secret, config.PROXY_SECRET
    ):
        raise HTTPException(status_code=401, detail="invalid proxy secret")


@app.exception_handler(nts.UpstreamError)
async def upstream_error_handler(_, exc: nts.UpstreamError):
    return JSONResponse(
        status_code=exc.status,
        content=Error(code="UPSTREAM_ERROR", message=str(exc)).model_dump(),
    )


@app.get("/health", tags=["meta"], summary="Liveness check")
async def health() -> dict:
    return {"status": "ok"}


@app.get(
    "/v1/kr/business/status/{brn}",
    response_model=BusinessStatus,
    tags=["business"],
    summary="사업자등록번호 상태 조회",
    dependencies=[Depends(require_proxy_secret)],
    responses={502: {"model": Error}, 503: {"model": Error}},
)
async def get_status(
    brn: str = Path(description="사업자등록번호 10자리 (하이픈 허용)", examples=["1234567890"]),
) -> BusinessStatus:
    return (await service.check_many([brn]))[0]


@app.post(
    "/v1/kr/business/status/batch",
    response_model=BatchResponse,
    tags=["business"],
    summary="사업자등록번호 상태 일괄 조회 (최대 100건)",
    dependencies=[Depends(require_proxy_secret)],
    responses={502: {"model": Error}, 503: {"model": Error}},
)
async def post_batch(req: BatchRequest) -> BatchResponse:
    results = await service.check_many(req.brns)
    return BatchResponse(count=len(results), results=results)
