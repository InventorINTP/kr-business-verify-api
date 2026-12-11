"""국세청 사업자등록정보 상태조회 클라이언트 (data.go.kr 15081808).

요청: POST {NTS_BASE_URL}/status?serviceKey=... , JSON {"b_no": ["1234567890", ...]} (최대 100건)
응답 필드명(b_stt, b_stt_cd, tax_type, tax_type_cd, end_dt, tax_type_change_dt)은
공개 사용 예제 기준이며, 실제 키로 1회 호출해 확인할 것 (README 참고).
"""
from __future__ import annotations

import httpx

from . import config


class UpstreamError(Exception):
    def __init__(self, message: str, status: int = 502):
        super().__init__(message)
        self.status = status


async def fetch_status(
    brns: list[str], client: httpx.AsyncClient | None = None
) -> dict[str, dict]:
    """brn -> 국세청 원본 data 항목. 국세청이 누락한 번호는 결과에 없다."""
    if not config.NTS_SERVICE_KEY:
        raise UpstreamError("NTS_SERVICE_KEY is not configured", status=503)
    own = client is None
    client = client or httpx.AsyncClient(timeout=config.UPSTREAM_TIMEOUT)
    try:
        try:
            resp = await client.post(
                f"{config.NTS_BASE_URL}/status",
                params={"serviceKey": config.NTS_SERVICE_KEY},
                json={"b_no": brns},
                headers={"Accept": "application/json"},
            )
        except httpx.HTTPError as e:
            raise UpstreamError(f"NTS request failed: {type(e).__name__}") from e
    finally:
        if own:
            await client.aclose()
    if resp.status_code != 200:
        raise UpstreamError(f"NTS returned HTTP {resp.status_code}")
    try:
        body = resp.json()
    except ValueError as e:
        raise UpstreamError("NTS returned non-JSON body") from e
    if body.get("status_code") != "OK":
        raise UpstreamError(f"NTS status_code={body.get('status_code')!r}")
    return {item["b_no"]: item for item in body.get("data", []) if "b_no" in item}
