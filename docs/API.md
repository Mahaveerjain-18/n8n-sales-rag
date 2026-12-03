# HTTP API

Default local base URL: `http://127.0.0.1:8000`. JSON request bodies are limited to 5 MiB; chunked uploads are not supported. Data endpoints require `Authorization: Bearer <API_TOKEN>`. The application rejects startup with a token shorter than 24 characters.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/health` | Liveness check; no authorization required |
| POST | `/v1/orders/import` | Import `{"orders":[...]}` or `{"rows":[...]}`, optionally `covered_dates` |
| POST | `/v1/demo/seed` | Seed 28 days of stable synthetic orders through yesterday. Accepts `{}` and returns the import counts and `report_date`. Available only with `DUMMY_ORDERS_ENABLED=true`. |
| POST | `/v1/reports/run` | `{"date":"2026-12-02"}` or `{}` for yesterday in business timezone. Set `"export_html":true` to render the review. |
| GET | `/v1/reports` | Most recent 30 report revisions |
| GET | `/v1/reports/<report_id>` | Retrieve an immutable saved report |
| POST | `/v1/deliveries` | `{"report_id":"...","priority":"routine"}`; priority may be `alert` |
| GET | `/v1/deliveries` | Most recent 100 outbox entries |
| POST | `/v1/promotions/preview` | `{"campaign":{...},"customers":[...]}`; approval-gated, no sending |

Imports return inserted, updated, unchanged and duplicate-order counts plus the covered dates. Reports contain `metrics`, `comparisons`, `alerts`, `needs_alert`, `history`, `analysis`, `id`, `fingerprint`, and `created_at`.

```sh
curl --fail-with-body http://localhost:8000/v1/reports/run \
  -H "Authorization: Bearer $API_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"date":"2026-12-02"}'
```

Unchanged metric evidence, configured thresholds and AI configuration reuse a saved report. Changes create a new revision. The date plus a content digest forms the report ID. Concurrent identical report generation may incur redundant model calls, but storage keeps one revision.

An HTML export requires `REPORT_EXPORT_DIR` to point to a writable directory on the analytics service. Each request with `"export_html":true` writes a unique dated `.html` file and refreshes `latest.html`. The response includes `html_export` with the two filenames and the generation timestamp. Rendering a saved review does not trigger another AI call.

The isolated dummy-order service can also set `REPORT_REVIEW_PORT` to a port published on loopback. Exports then include an `html_export.url` pointing to `/reviews/<archived-filename>`. This read-only route serves that individual review without an API token. Data API endpoints still require authentication. Leave this option disabled for real order data.

Delivery states: `dry_run`, `sending`, `accepted`, `unknown`, `retry_allowed`. `unknown` and `sending` require operator review before another provider attempt. A second request for the same report, mode, recipient and template reuses its outbox entry. Dry-run and live entries have distinct IDs. See [operations](OPERATIONS.md).

Errors use `{"error":"..."}`. Typical statuses: 400 invalid data or missing coverage, 401 authentication failure, 404 missing path/report, 413 invalid request size, 415 unsupported content type, 503 incomplete live-provider configuration, 500 unexpected internal failure. Uncertain provider delivery returns a persisted `unknown` state with HTTP 200; clients must inspect it. The included n8n workflow does so.

The API is intended for a trusted internal n8n deployment. A single shared API token authorizes both ingestion and reporting; there are no tenant roles, per-endpoint scopes or public rate limits. The reconciliation command is CLI-only to keep delivery recovery an explicit operator operation.
