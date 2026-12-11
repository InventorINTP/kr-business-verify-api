# MCP and n8n examples — Korea Business Status Verification API

Copy-paste material for putting this API into an agent or a workflow. Everything here was run against the live service on **2026-12-12 (KST)**; the verification log is at the end.

This service has **no MCP endpoint of its own**. Two ways to give an agent the same answer:

1. **Apify KYB Actor over the official Apify MCP server** — pay per company record, one `APIFY_TOKEN`, nothing to build (§2).
2. **Wrap this REST call in n8n's MCP Server Trigger** — five minutes, no code, if you already run n8n (§3.3).

For plain automation, one n8n HTTP Request node is enough (§3).

---

## 0. What you are connecting to

| Route | Base URL | Auth | Notes |
|---|---|---|---|
| RapidAPI (recommended) | `https://korea-business-verify-api.p.rapidapi.com` | `x-rapidapi-key` + `x-rapidapi-host` | listing: <https://rapidapi.com/inventorintp/api/korea-business-verify-api> |
| Render origin | `https://kr-business-verify-api.onrender.com` | `X-RapidAPI-Proxy-Secret: <secret>` | the origin only accepts requests carrying the RapidAPI firewall secret; RapidAPI adds that header for you |

| Method · path | What | Metering |
|---|---|---|
| `GET /v1/kr/business/status/{brn}` | one business number (hyphens allowed) | 1 call |
| `POST /v1/kr/business/status/batch` | up to 100 numbers in one call, input order kept, duplicates removed | 1 call |
| `GET /health` | liveness | free |

`state` is one of `active` (계속사업자), `suspended` (휴업자), `closed` (폐업자), `not_found`, `invalid_format` (checksum failed — the call never reaches the NTS, so it costs no upstream quota). Every result carries `evidence.evidence_id`, `evidence.checked_at` and `evidence.cached`, which is what you show a compliance auditor later.

Live answer for `124-81-00998`:

```json
{"brn": "1248100998", "state": "active", "state_text": "계속사업자",
 "tax_type": "부가가치세 일반과세자", "tax_type_code": "01",
 "closed_date": null, "tax_type_change_date": null,
 "evidence": {"evidence_id": "78d938e9687244159ea3b80e096a3d55",
              "checked_at": "2026-12-11T22:56:28Z",
              "source": "NTS (국세청 사업자등록정보 상태조회, data.go.kr 15081808)",
              "cached": false}}
```

---

## 1. cURL — the two calls you will actually use

```bash
# one company
curl -s "https://korea-business-verify-api.p.rapidapi.com/v1/kr/business/status/124-81-00998" \
  -H "x-rapidapi-key: $RAPIDAPI_KEY" \
  -H "x-rapidapi-host: korea-business-verify-api.p.rapidapi.com"

# a supplier list — one call, up to 100 numbers, order preserved
curl -s -X POST "https://korea-business-verify-api.p.rapidapi.com/v1/kr/business/status/batch" \
  -H "x-rapidapi-key: $RAPIDAPI_KEY" \
  -H "x-rapidapi-host: korea-business-verify-api.p.rapidapi.com" \
  -H "Content-Type: application/json" \
  -d '{"brns": ["124-81-00998", "123-45-67890", "000-00-00000"]}'
```

The batch body field is **`brns`**, not `businessNumbers` (a wrong field name returns `422`). Trimmed live answer:

```json
{"count": 3, "results": [
  {"brn": "1248100998", "state": "active", "state_text": "계속사업자",
   "tax_type": "부가가치세 일반과세자", "evidence": {"evidence_id": "9c2eed36…", "cached": true}},
  {"brn": "1234567890", "state": "invalid_format",
   "state_text": "형식 또는 체크섬 오류 (국세청 조회 안 함)"},
  {"brn": "0000000000", "state": "not_found"}]}
```

Errors are `{"code": "UPSTREAM_ERROR", "message": "…"}` with `502`/`503`; a deployment without the NTS key answers `503 NTS_SERVICE_KEY is not configured` rather than inventing a status.

---

## 2. MCP — Apify KYB Actor, through the official Apify MCP server

The Actor `inventorintp/korea-corporate-kyb-radar` wraps the Financial Services Commission company registry (data.go.kr 15043184): registration profile, affiliates and consolidated subsidiaries. It is a different dataset from the NTS status check above (open/closed, not corporate-group structure), so an agent can hold both.

### 2.1 Hosted server

Add this URL as a custom connector in Claude Desktop (Settings → Connectors → Add custom connector) and sign in with Apify — OAuth, no token in the file:

```
https://mcp.apify.com?tools=inventorintp/korea-corporate-kyb-radar
```

Cursor, with a Bearer token instead of OAuth:

```json
{
  "mcpServers": {
    "apify-kyb": {
      "url": "https://mcp.apify.com?tools=inventorintp/korea-corporate-kyb-radar",
      "headers": {
        "Authorization": "Bearer YOUR_APIFY_TOKEN"
      }
    }
  }
}
```

### 2.2 Local stdio server

```json
{
  "mcpServers": {
    "apify-kyb": {
      "command": "npx",
      "args": [
        "-y",
        "@apify/actors-mcp-server",
        "--tools",
        "inventorintp/korea-corporate-kyb-radar"
      ],
      "env": {
        "APIFY_TOKEN": "YOUR_APIFY_TOKEN"
      }
    }
  }
}
```

Node.js 22+; `APIFY_TOKEN` from Apify Console → Settings → API tokens.

### 2.3 What the agent calls

The Actor becomes the tool **`inventorintp--korea-corporate-kyb-radar`**. Through `call-actor`:

```json
{"tool": "call-actor",
 "arguments": {
   "actor": "inventorintp/korea-corporate-kyb-radar",
   "input": {"companies": ["삼성전자"], "mode": "company_profile"},
   "callOptions": {"maxTotalChargeUsd": 0.05}}}
```

`call-actor` returns the run status and the dataset ID (it waits 30 s by default, up to 45); read the rows with:

```json
{"tool": "get-dataset-items", "arguments": {"datasetId": "THE_DATASET_ID", "limit": 10}}
```

`mode` is one of `company_profile`, `affiliates`, `consolidated_subsidiaries`, `full_kyb`. `companies` takes the Korean legal name (`삼성전자`), `name|CRNO`, or the 13-digit corporate registration number alone; up to 50 companies per run. Pricing: **$4.90 per 1,000 company records** (pay per event), so cap a test run with `maxTotalChargeUsd`.

---

## 3. n8n

### 3.1 HTTP Request node — batch check

| Field | Value |
|---|---|
| Method | `POST` |
| URL | `https://korea-business-verify-api.p.rapidapi.com/v1/kr/business/status/batch` |
| Header | `x-rapidapi-key` = your RapidAPI key |
| Header | `x-rapidapi-host` = `korea-business-verify-api.p.rapidapi.com` |
| Send Body | on, JSON: `{"brns": ["124-81-00998", "123-45-67890"]}` |

```json
{
  "parameters": {
    "method": "POST",
    "url": "https://korea-business-verify-api.p.rapidapi.com/v1/kr/business/status/batch",
    "sendHeaders": true,
    "headerParameters": {
      "parameters": [
        {"name": "x-rapidapi-key", "value": "YOUR_RAPIDAPI_KEY"},
        {"name": "x-rapidapi-host", "value": "korea-business-verify-api.p.rapidapi.com"}
      ]
    },
    "sendBody": true,
    "specifyBody": "json",
    "jsonBody": "{\"brns\": [\"124-81-00998\", \"123-45-67890\"]}",
    "options": {"timeout": 60000}
  },
  "name": "NTS status (batch)",
  "type": "n8n-nodes-base.httpRequest",
  "typeVersion": 4.2,
  "position": [260, 300]
}
```

Feed `brns` from a previous node instead of literals when you are checking a supplier sheet — `jsonBody` can be an expression such as `={{ JSON.stringify({ brns: $json.brns }) }}`.

### 3.2 Importable workflow

**Workflows → ⋯ → Import from File** → [`n8n/brn-batch-verify.json`](n8n/brn-batch-verify.json):

- Manual Trigger → HTTP Request (the batch call above) → Code that emits one item per company, adds `needs_review` (`closed`, `suspended`, `not_found`, `invalid_format`) and an `evidence_id` column for your audit sheet.

Replace `YOUR_RAPIDAPI_KEY`, then point the output at Google Sheets, Airtable, Slack or your CRM.

### 3.3 Turn this REST call into an MCP tool with n8n (no code)

If your agents talk MCP and you already run n8n, you do not need a separate MCP deployment:

1. Add an **MCP Server Trigger** node. Pick **Streamable HTTP**, set a path (e.g. `brn-verify`), and choose Bearer or Header auth so the endpoint is not open.
2. Attach an **HTTP Request tool** node to its tool connector: method `POST`, URL `https://korea-business-verify-api.p.rapidapi.com/v1/kr/business/status/batch`, the two RapidAPI headers, JSON body `{"brns": [...]}`, and a tool description such as *"Check whether Korean companies are currently active. Pass brns as an array of 10-digit business numbers."*
3. Publish the workflow, copy the production MCP URL the node shows, and add it to your client:

```json
{
  "mcpServers": {
    "kr-business-verify": {
      "url": "https://YOUR-N8N-HOST/mcp/brn-verify",
      "headers": { "Authorization": "Bearer YOUR_N8N_MCP_TOKEN" }
    }
  }
}
```

The agent now calls your API with the schema `brns: string[]`. The same trick wraps any endpoint in this repo.

---

## 4. Gotchas

- **`invalid_format` is not an error.** A checksum failure means the number cannot exist; the NTS is never called, so it costs nothing and returns instantly. Validate it upstream rather than retrying.
- **`not_found` means "not registered at the NTS"**, which is what an unregistered supplier looks like — treat it as a lead for manual review, not as a system failure.
- **NTS data refreshes roughly every 30 minutes**, and newly opened businesses take 1–2 days to appear. A company that opened this morning may still be `not_found`.
- **Batch is one call for up to 100 numbers.** On a metered plan, never loop single lookups over a supplier list.
- **This is not a certificate.** It reports the NTS status field; do not present it to a counterparty as an official proof document.
- **`evidence.cached: true`** means you got a cached answer — `checked_at` is the timestamp of the original lookup, so quote that, not "now".

---

## 5. What was verified (2026-12-12, KST)

| Check | Result |
|---|---|
| `GET /health` on the Render origin | `200 {"status":"ok"}` |
| Same call without the firewall header | `401 invalid proxy secret` (fail-closed) |
| `GET /v1/kr/business/status/124-81-00998` with the gateway secret | `200`, `state: active`, `tax_type: 부가가치세 일반과세자`, `evidence_id` present |
| `POST /v1/kr/business/status/batch` with `{"brns": [...]}` | `200`, `count: 3`, `active` / `invalid_format` / `not_found` in input order |
| Same batch with `{"businessNumbers": [...]}` | `422` — the field really is `brns` |
| `korea-business-verify-api.p.rapidapi.com` | answers `401 Invalid API key` without a key, i.e. the listing is live |
| Actor ID and price | read from the Apify API (`inventorintp/korea-corporate-kyb-radar`, `company-record` $0.0049) |

Not executed: a billed Actor run through MCP, and an end-to-end call with a RapidAPI **buyer** key (the live calls above used the gateway's own firewall header, which is the same path the gateway uses for buyers).
