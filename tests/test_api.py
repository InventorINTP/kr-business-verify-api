import asyncio

import httpx
import pytest
from fastapi.testclient import TestClient

from app import brn as brnlib
from app import config, nts, service
from app.main import app
from app.nts import UpstreamError, fetch_status as real_fetch_status


def make_valid(prefix9: str) -> str:
    for c in range(10):
        cand = prefix9 + str(c)
        if brnlib.is_format_valid(cand):
            return cand
    raise AssertionError


ACTIVE = make_valid("123456789")
CLOSED = make_valid("987654321")
UNKNOWN = make_valid("111222333")

NTS_ITEMS = {
    ACTIVE: {"b_no": ACTIVE, "b_stt": "계속사업자", "b_stt_cd": "01",
             "tax_type": "부가가치세 일반과세자", "tax_type_cd": "01", "end_dt": ""},
    CLOSED: {"b_no": CLOSED, "b_stt": "폐업자", "b_stt_cd": "03",
             "tax_type": "부가가치세 면세사업자", "tax_type_cd": "02", "end_dt": "20240131"},
    UNKNOWN: {"b_no": UNKNOWN, "b_stt": "", "b_stt_cd": "",
              "tax_type": "국세청에 등록되지 않은 사업자등록번호입니다.", "tax_type_cd": ""},
}


@pytest.fixture(autouse=True)
def _reset(monkeypatch):
    service.clear_cache()
    monkeypatch.setattr(config, "PROXY_SECRET", "")
    monkeypatch.setattr(config, "NTS_SERVICE_KEY", "test-key")
    calls = []

    async def fake_fetch(brns, client=None):
        calls.append(list(brns))
        return {b: NTS_ITEMS[b] for b in brns if b in NTS_ITEMS}

    monkeypatch.setattr(nts, "fetch_status", fake_fetch)
    return calls


@pytest.fixture
def calls(_reset):
    return _reset


client = TestClient(app)


def test_checksum():
    assert brnlib.is_format_valid(ACTIVE)
    assert not brnlib.is_format_valid("1234567890") or ACTIVE == "1234567890"
    assert not brnlib.is_format_valid("12345")
    assert not brnlib.is_format_valid("abcdefghij")
    assert brnlib.normalize("123-45-67890") == "1234567890"


def test_single_active():
    r = client.get(f"/v1/kr/business/status/{ACTIVE}")
    assert r.status_code == 200
    j = r.json()
    assert j["state"] == "active"
    assert j["tax_type"] == "부가가치세 일반과세자"
    assert j["closed_date"] is None
    assert j["evidence"]["cached"] is False and len(j["evidence"]["evidence_id"]) == 32


def test_hyphenated_input():
    h = f"{ACTIVE[:3]}-{ACTIVE[3:5]}-{ACTIVE[5:]}"
    assert client.get(f"/v1/kr/business/status/{h}").json()["brn"] == ACTIVE


def test_closed_and_not_found():
    j = client.get(f"/v1/kr/business/status/{CLOSED}").json()
    assert j["state"] == "closed" and j["closed_date"] == "20240131"
    assert client.get(f"/v1/kr/business/status/{UNKNOWN}").json()["state"] == "not_found"


def test_invalid_format_not_sent_upstream(calls):
    j = client.get("/v1/kr/business/status/1234").json()
    assert j["state"] == "invalid_format"
    assert calls == []


def test_cache_second_call(calls):
    client.get(f"/v1/kr/business/status/{ACTIVE}")
    j = client.get(f"/v1/kr/business/status/{ACTIVE}").json()
    assert j["evidence"]["cached"] is True
    assert len(calls) == 1


def test_batch_order_dedupe_and_mixed(calls):
    body = {"brns": [CLOSED, "bad", ACTIVE, CLOSED]}
    j = client.post("/v1/kr/business/status/batch", json=body).json()
    assert j["count"] == 4
    assert [x["state"] for x in j["results"]] == ["closed", "invalid_format", "active", "closed"]
    assert calls == [[CLOSED, ACTIVE]]  # 중복 제거, 형식오류 제외, 1회 호출


def test_batch_limit():
    assert client.post("/v1/kr/business/status/batch", json={"brns": [ACTIVE] * 101}).status_code == 422
    assert client.post("/v1/kr/business/status/batch", json={"brns": []}).status_code == 422


def test_proxy_secret(monkeypatch):
    monkeypatch.setattr(config, "PROXY_SECRET", "s3cret")
    url = f"/v1/kr/business/status/{ACTIVE}"
    assert client.get(url).status_code == 401
    assert client.get(url, headers={"X-RapidAPI-Proxy-Secret": "nope"}).status_code == 401
    assert client.get(url, headers={"X-RapidAPI-Proxy-Secret": "s3cret"}).status_code == 200
    assert client.get("/health").status_code == 200  # health는 인증 불필요


def test_upstream_error_mapped(monkeypatch):
    async def boom(brns, client=None):
        raise nts.UpstreamError("NTS returned HTTP 500")

    monkeypatch.setattr(nts, "fetch_status", boom)
    r = client.get(f"/v1/kr/business/status/{ACTIVE}")
    assert r.status_code == 502 and r.json()["code"] == "UPSTREAM_ERROR"


# ---- nts.fetch_status 자체 테스트 (httpx MockTransport) ----
def _run(handler, brns):
    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            return await real_fetch_status(brns, c)
    return asyncio.run(go())


def test_nts_client_parses_and_sends_expected_request():
    seen = {}

    def handler(req: httpx.Request):
        seen["url"] = str(req.url)
        seen["body"] = req.content.decode()
        return httpx.Response(200, json={"status_code": "OK", "request_cnt": 1,
                                         "data": [NTS_ITEMS[ACTIVE]]})

    out = _run(handler, [ACTIVE])
    assert out[ACTIVE]["b_stt_cd"] == "01"
    assert "serviceKey=test-key" in seen["url"] and "/nts-businessman/v1/status" in seen["url"]
    assert ACTIVE in seen["body"] and '"b_no"' in seen["body"]


def test_nts_client_http_error_and_bad_status():
    with pytest.raises(UpstreamError, match="HTTP 500"):
        _run(lambda r: httpx.Response(500), [ACTIVE])
    with pytest.raises(UpstreamError, match="status_code"):
        _run(lambda r: httpx.Response(200, json={"status_code": "ERR"}), [ACTIVE])


def test_nts_client_missing_key(monkeypatch):
    monkeypatch.setattr(config, "NTS_SERVICE_KEY", "")
    with pytest.raises(UpstreamError) as e:
        _run(lambda r: httpx.Response(200), [ACTIVE])
    assert e.value.status == 503
