from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class BusinessState(str, Enum):
    active = "active"  # 계속사업자 (b_stt_cd=01)
    suspended = "suspended"  # 휴업자 (02)
    closed = "closed"  # 폐업자 (03)
    not_found = "not_found"  # 국세청에 등록되지 않은 번호
    invalid_format = "invalid_format"  # 형식/체크섬 오류 (국세청 호출 안 함)


class Evidence(BaseModel):
    evidence_id: str = Field(description="이 조회 결과의 고유 ID (감사·증빙용)")
    checked_at: str = Field(description="조회 시각 (UTC, ISO 8601)")
    source: str = Field(default="NTS (국세청 사업자등록정보 상태조회, data.go.kr 15081808)")
    cached: bool = Field(description="캐시 응답 여부. true면 checked_at은 원 조회 시각")


class BusinessStatus(BaseModel):
    brn: str = Field(description="정규화된 사업자등록번호 (숫자 10자리, 입력 그대로 에코)")
    state: BusinessState
    state_text: Optional[str] = Field(None, description="국세청 원문 상태 문구")
    tax_type: Optional[str] = Field(None, description="과세유형 원문 (예: 부가가치세 일반과세자)")
    tax_type_code: Optional[str] = None
    closed_date: Optional[str] = Field(None, description="폐업일 YYYYMMDD")
    tax_type_change_date: Optional[str] = Field(None, description="과세유형 전환일 YYYYMMDD")
    evidence: Evidence


class BatchRequest(BaseModel):
    brns: list[str] = Field(min_length=1, max_length=100, description="사업자등록번호 목록 (하이픈 허용)")


class BatchResponse(BaseModel):
    count: int
    results: list[BusinessStatus]


class Error(BaseModel):
    code: str
    message: str
