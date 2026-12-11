# 배포 상태 (2026-12-11)

| 항목 | 값 |
|---|---|
| 오리진 | **https://kr-business-verify-api.onrender.com** |
| Render 서비스 | `kr-business-verify-api` · `srv-dcdukaff3r2c73eknja0` |
| 플랜 / 리전 | free / oregon (유료 결제 없음) |
| 대시보드 | https://dashboard.render.com/web/srv-dcdukaff3r2c73eknja0 |
| 빌드 | `pip install -r requirements.txt` (runtime python) |
| 시작 | `uvicorn app.main:app --host 0.0.0.0 --port $PORT` |
| 헬스체크 | `/health` |
| 자동배포 | `main` 브랜치 커밋 시 (autoDeploy on) |
| 최초 배포 | `dep-dcdukanf3r2c73eknk7g` → `live` (2026-12-11 21:19 KST) |
| 테스트 | `pytest -q` → **13 passed** |

## 라이브 검증 (2026-12-11 21:19 KST)

| 호출 | 결과 |
|---|---|
| `GET /health` | 200 `{"status":"ok"}` |
| `GET /docs` | 200 |
| `GET /v1/kr/business/status/123-45-67890` | 200 `state=invalid_format` (체크섬 오류 → 국세청 호출 안 함, 의도된 동작) |
| `GET /v1/kr/business/status/123-45-67891` (체크섬 유효) | 503 `{"code":"UPSTREAM_ERROR","message":"NTS_SERVICE_KEY is not configured"}` |

→ 코드·배포·오류 매핑은 정상. **국세청 인증키만 넣으면 실데이터가 응답된다.**

## 남은 단계: `NTS_SERVICE_KEY`

1. `https://www.data.go.kr` 회원가입 — 5단계(회원구분 → 약관동의 → 정보입력 → **본인인증** → 가입완료).
   본인인증은 휴대폰/공동인증서 등 계정 주인만 가능. 기존 계정이 있으면 아이디·비밀번호 또는 네이버·카카오 간편로그인으로 로그인.
2. 로그인 후 `https://www.data.go.kr/data/15081808/openapi.do` → **활용신청** → 활용목적 입력.
   심의유형이 **개발단계 자동승인 / 운영단계 자동승인**이라 신청 즉시 승인된다.
3. 마이페이지 → 인증키(일반 인증키, **Decoding** 값) 확인.
   활용신청의 '활용목적'에 그대로 쓸 수 있는 초안:
   > 해외 바이어·수입자가 거래 전에 한국 공급사의 영업 상태(휴·폐업, 과세유형)를 API로 확인할 수 있는 B2B 검증 서비스를 운영합니다. 조회 결과마다 고유 evidence_id와 조회 시각을 반환해 감사 증빙으로 사용하며, 1일 100만 건 한도 내에서 단건·배치(최대 100건)로 호출합니다.
4. Render 대시보드 → 이 서비스 → Environment → `NTS_SERVICE_KEY` 추가 → 저장(자동 재배포).
   같은 화면에서 `RAPIDAPI_PROXY_SECRET` 을 넣으면 RapidAPI 경유 요청만 허용된다(값이 비어 있으면 인증 없이 공개).
   키를 볼트의 named secret으로 넣어 두면, 값이 노출되지 않은 채 아래처럼 API로도 설정할 수 있다:
   ```bash
   curl -X PUT "https://api.render.com/v1/services/srv-dcdukaff3r2c73eknja0/env-vars" \
     -H "Authorization: Bearer $RENDER_API_KEY" -H "Content-Type: application/json" \
     -d "[{\"key\":\"NTS_SERVICE_KEY\",\"value\":\"$NTS_SERVICE_KEY\"}]"
   ```

## 배포 자동화 상태 (2026-12-11 확인)

- 서비스 설정에는 `autoDeployTrigger: On Commit`(main)로 되어 있으나, **push 후 자동 배포가 실제로 걸리지 않았다.**
  커밋 `87a3321`, `ec7a1ff` 모두 Render API로 수동 트리거(`trigger: api`)해 배포했다.
- 원인 추정: 새로 만든 레포가 Render의 GitHub App 설치 범위에 들어 있지 않아 webhook이 붙지 않음.
  해결은 Render 대시보드 Settings → Build → Source 옆 연필(Edit) → `Configure account`에서 이 레포 접근을 허용하거나,
  Deploy Hook(`https://api.render.com/deploy/srv-dcdukaff3r2c73eknja0?key=…`, Settings에 표시됨)을 CI에서 호출하는 방법.
- 그때까지는 커밋 후 `POST https://api.render.com/v1/services/srv-dcdukaff3r2c73eknja0/deploys`로 수동 배포하면 된다.

공식 스펙(활용신청 페이지의 Swagger 모델)으로 응답 필드명을 확인했다:
`b_no, b_stt, b_stt_cd, tax_type, tax_type_cd, end_dt, utcc_yn, tax_type_change_dt, invoice_apply_dt, rbf_tax_type, rbf_tax_type_cd`,
응답 봉투는 `status_code / request_cnt / data`(진위확인은 `match_cnt` 추가).
현재 파서(`app/service.py::_parse`)가 쓰는 필드명은 모두 일치하며, `utcc_yn`·`invoice_apply_dt`·`rbf_*`(직전 과세유형)는 아직 응답에 노출하지 않는다.

## 알려진 동작

- Render 무료 플랜은 **15분 유휴 시 슬립**, 다음 호출에 20~30초 소요.
- 캐시는 인메모리(TTL 1800초)이고 인스턴스별이다. 인스턴스를 늘리면 Redis로 교체.
- 국세청 데이터는 30분 주기 갱신, 신규 개업자는 반영까지 1~2일.

## 갱신 (2026-12-12 확인)

- **`NTS_SERVICE_KEY` 설정 완료 — 실데이터 응답 확인.** `GET /v1/kr/business/status/124-81-00998`
  (게이트웨이 시크릿 헤더 경유) → `200`, `state=active`, `state_text=계속사업자`,
  `tax_type=부가가치세 일반과세자`, `evidence_id` 발급. 위 "남은 단계: NTS_SERVICE_KEY"는 처리된 것으로 본다.
- `POST /v1/kr/business/status/batch` 본문 필드는 **`brns`** (예: `{"brns": ["124-81-00998"]}`).
  `businessNumbers`로 보내면 `422`가 난다.
- RapidAPI 상장: <https://rapidapi.com/inventorintp/api/korea-business-verify-api>
  (`korea-business-verify-api.p.rapidapi.com`) — 게이트웨이가 붙이는 `X-RapidAPI-Proxy-Secret`로 오리진 인증이 통과한다.
- 복붙 예제: [examples/mcp-n8n.md](examples/mcp-n8n.md)
