"""사업자등록번호(BRN) 정규화 및 체크섬 검증."""
from __future__ import annotations

import re

_WEIGHTS = (1, 3, 7, 1, 3, 7, 1, 3, 5)


def normalize(raw: str) -> str:
    """하이픈/공백 제거. 숫자만 남긴다."""
    return re.sub(r"[\s-]", "", raw or "")


def is_format_valid(brn: str) -> bool:
    """10자리 숫자 + 체크디지트 일치 여부 (정규화된 입력 기준)."""
    if not re.fullmatch(r"\d{10}", brn):
        return False
    d = [int(c) for c in brn]
    total = sum(w * x for w, x in zip(_WEIGHTS, d[:9]))
    total += (d[8] * 5) // 10
    return (10 - total % 10) % 10 == d[9]
