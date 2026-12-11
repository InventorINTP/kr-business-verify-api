# Korea Business Status Verification API (MVP)

국세청 사업자등록정보 상태조회(data.go.kr 15081808)를 감싼 FastAPI 서비스.
`regulatory-data-api`와 별도 서비스로 배포하는 것을 전제로 한다.

## 엔드포인트
| Method | Path | 설명 |
|---|---|---|
| GET | `/v1/kr/business/status/{brn}` | 단건 조회 (하이픈 허용) |
| POST | `/v1/kr/business/status/batch` | 최대 100건, 입력 순서 유지, 중복 제거 |
| GET | `/health` | 헬스체크 (인증 없음) |

상태 값: `active` / `suspended` / `closed` / `not_found` / `invalid_format`
(`invalid_format`은 체크섬 오류로 국세청에 보내지 않음 → 쿼터 절약)

## 복붙 예제 (MCP · n8n)
- [examples/mcp-n8n.md](examples/mcp-n8n.md) — Claude Desktop / Cursor `mcpServers` JSON(Apify KYB 액터 경유 및 n8n MCP Server Trigger로 이 API 감싸기), n8n HTTP Request 노드 설정, 가져오기 가능한 워크플로우 [`examples/n8n/brn-batch-verify.json`](examples/n8n/brn-batch-verify.json).

## 라이브
- 오리진: **https://kr-business-verify-api.onrender.com** (Render 무료 플랜, 오리건)
- 배포·검증 기록과 남은 준비물(국세청 인증키)은 [LIVE.md](LIVE.md) 참고.

## 실행
```bash
pip install -r requirements.txt
cp .env.example .env   # 값 채우기 (export로 환경변수 설정)
uvicorn app.main:app --port 8000
pytest -q
python3 scripts_export_openapi.py   # openapi.yaml 재생성
```
Render 시작 명령: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`

## 배포 전 반드시 확인 (이번 세션에서 검증하지 못한 것)
1. **실제 키로 1회 호출**해 응답 필드명 확인: `b_stt`, `b_stt_cd`, `tax_type`, `tax_type_cd`, `end_dt`, `tax_type_change_dt`.
   필드명은 공개 사용 예제 기준이고 공식 문서 페이지에서는 확인하지 못했다. 다르면 `app/service.py::_parse`만 수정.
2. 미등록 번호 응답 형태(`b_stt_cd`가 빈 문자열로 온다는 가정) — 가정이 틀리면 `not_found` 판정이 바뀐다.
3. 국세청 데이터의 **유료 재판매 조건** (이용허락 "제한 없음"이나 포털 정책 세부 미확인). 국세데이터담당관실 044-204-2370.
4. 운영 계정 전환 시 트래픽 증설(활용사례 등록 필요). 개발 계정 한도는 1,000,000.
5. 인메모리 캐시는 인스턴스별이다. 인스턴스를 늘리면 Redis로 교체.

## 알려진 한계
- 진위확인(`/validate`, 대표자명 필요)은 개인정보 이슈로 미구현.
- 공정위 통신판매업 조회, 모니터링/웹훅, 종합 판정(`/check`)은 미구현 (2단계).
