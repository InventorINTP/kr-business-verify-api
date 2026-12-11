from __future__ import annotations

import time
import uuid
from datetime import datetime, timezone

import httpx

from . import brn as brnlib
from . import config, nts
from .models import BusinessState, BusinessStatus, Evidence

_STATE_BY_CODE = {
    "01": BusinessState.active,
    "02": BusinessState.suspended,
    "03": BusinessState.closed,
}

# brn -> (expires_at_monotonic, checked_at_iso, state-fields dict)
_cache: dict[str, tuple[float, str, dict]] = {}


def clear_cache() -> None:
    _cache.clear()


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _evidence(checked_at: str, cached: bool) -> Evidence:
    return Evidence(evidence_id=uuid.uuid4().hex, checked_at=checked_at, cached=cached)


def _blank(value) -> str | None:
    v = (value or "").strip() if isinstance(value, str) else value
    return v or None


def _parse(item: dict | None) -> dict:
    """국세청 원본 항목 -> 내부 필드. 빈 b_stt_cd는 '미등록'으로 취급."""
    if not item:
        return {"state": BusinessState.not_found}
    code = _blank(item.get("b_stt_cd"))
    state = _STATE_BY_CODE.get(code or "", BusinessState.not_found)
    return {
        "state": state,
        "state_text": _blank(item.get("b_stt")),
        "tax_type": _blank(item.get("tax_type")),
        "tax_type_code": _blank(item.get("tax_type_cd")),
        "closed_date": _blank(item.get("end_dt")),
        "tax_type_change_date": _blank(item.get("tax_type_change_dt")),
    }


async def check_many(
    raw_brns: list[str], client: httpx.AsyncClient | None = None
) -> list[BusinessStatus]:
    """입력 순서를 유지해 결과를 돌려준다. 형식 오류는 국세청에 보내지 않는다."""
    now_m = time.monotonic()
    normalized = [brnlib.normalize(r) for r in raw_brns]
    to_fetch: list[str] = []
    for b in dict.fromkeys(normalized):  # 중복 제거, 순서 유지
        if not brnlib.is_format_valid(b):
            continue
        hit = _cache.get(b)
        if hit and hit[0] > now_m:
            continue
        to_fetch.append(b)

    fetched: dict[str, dict] = {}
    if to_fetch:
        fetched = await nts.fetch_status(to_fetch, client)
        checked_at = _now_iso()
        exp = now_m + config.CACHE_TTL_SECONDS
        for b in to_fetch:
            _cache[b] = (exp, checked_at, _parse(fetched.get(b)))

    out: list[BusinessStatus] = []
    fetched_now = set(to_fetch)
    for b in normalized:
        if not brnlib.is_format_valid(b):
            out.append(
                BusinessStatus(
                    brn=b,
                    state=BusinessState.invalid_format,
                    state_text="형식 또는 체크섬 오류 (국세청 조회 안 함)",
                    evidence=_evidence(_now_iso(), cached=False),
                )
            )
            continue
        _, checked_at, fields = _cache[b]
        out.append(
            BusinessStatus(
                brn=b, **fields, evidence=_evidence(checked_at, cached=b not in fetched_now)
            )
        )
    return out
