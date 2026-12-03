# Setup and integrations

## 1. Local demonstration

```sh
python3 -m aaplaswad demo
python3 -m unittest discover -s tests -v
```

No third-party Python runtime packages are required. Linux images need timezone data; the supplied Python slim image includes system timezone data. On hosts without the IANA database, install system timezone data or the Python `tzdata` package.

## 2. Configure the service

```sh
cp .env.example .env
python3 -c 'import secrets; print(secrets.token_urlsafe(32))'
```

Replace `API_TOKEN` in `.env` with that random value. `.env` is ignored by version control. The CLI reads process environment variables; it does not automatically load `.env`. For a trusted local `.env` written by you:

```sh
set -a
. ./.env
set +a
python3 -m aaplaswad serve
```

The service listens at `http://127.0.0.1:8000`. `/health` is unauthenticated; all data endpoints need `Authorization: Bearer <API_TOKEN>`. There is no browser sign-in screen.

## 3. Docker and n8n

Start Docker Desktop or your Docker daemon, then:

```sh
docker compose up --build -d
docker compose ps
```

Open `http://localhost:5678` and finish n8n's first-run owner setup. Import **one** workflow for the chosen data source:

- `n8n/nightly-database.json`: source orders already reside in the analytics SQLite database.
- `n8n/nightly-google-sheets.json`: read a full Google Sheet, import the orders, then generate and deliver the report in a single execution.
- `n8n/nightly-dummy-gemini.json`: generate dummy orders and a Gemini report for the previous day. Use a dedicated analytics database with `DUMMY_ORDERS_ENABLED=true`, `AI_PROVIDER=gemini`, and `WHATSAPP_ENABLED=false`. The service rejects simultaneous dummy orders and live WhatsApp.

Create a **Header Auth** credential named `AaplaSwad API`: header name `Authorization`, value `Bearer YOUR_API_TOKEN`. Select it on **every HTTP Request node** in the chosen workflow. No credential IDs or secrets are embedded in the JSON exports.

The HTTP nodes use `http://analytics:8000` inside the Compose network. If n8n is containerized but the API runs on the host, use `http://host.docker.internal:8000` where supported and configure the host service/network appropriately. For n8n Cloud, deploy the API behind authenticated HTTPS; localhost and the Compose service name are not reachable from the cloud.

For the database workflow, import source data into the service's database, not a separate host database. For example:

```sh
curl --fail-with-body http://localhost:8000/v1/orders/import \
  -H "Authorization: Bearer $API_TOKEN" \
  -H "Content-Type: application/json" \
  --data-binary @demo-output/orders.json
```

Demo dates are fixed; the imported workflow reports yesterday by default. For a historical manual test, set the **Generate daily report** node's JSON body to `{"date":"2026-12-02"}`, execute it, then restore `{}` before publishing.

The workflow runs daily at **00:10 Asia/Kolkata** and reports the previous date. If you change business timezone, change both the API setting and n8n workflow timezone. Test manually, inspect saved reports and dry-run deliveries, and then save/publish the workflow. The dummy workflow supplies 28 days of stable synthetic history on each run. Repeated dates reuse the same order IDs and values. Scheduled executions require the host and n8n to be running at the scheduled time. [Schedule documentation](https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.scheduletrigger/).

Create an n8n Error Workflow using an Error Trigger and your approved operator-notification destination; select it in workflow settings. Upstream connection failures and validation errors stop the workflow and must be reviewed. The included exports route uncertain WhatsApp outcomes to Stop And Error rather than silently treating them as delivered.

The Compose file uses n8n's `stable` channel. The integration check imported both workflows in n8n 2.44.6 and ran the database workflow manually and on an accelerated schedule. Pin `N8N_IMAGE` to a release or digest after validating your deployment. See [verification](VERIFICATION.md) for what was tested.

## 4. Google Sheets

### Send a report to Google Sheets from Execute

Open the **AaplaSwad - Execute to Google Sheets** workflow. Import `n8n/manual-google-sheets-report.json` first if using a different n8n instance, then attach the local API Header Auth credential to its HTTP Request steps. This workflow runs on demand and can coexist with the nightly demo.

Set `REPORT_EXPORT_DIR` on the analytics service to a writable report directory, and `REPORT_REVIEW_PORT` to the port you publish on loopback for the dummy-order service. For Docker, mount the report directory on the host to open the files directly. Each **Execute** run preserves a dated review and refreshes `latest.html`. The **Generate daily report** node lists the new filename and link in its `html_export` output. Links work on the computer that runs n8n while the analytics service is running.

1. Open the AaplaSwad Daily Reports workbook in Google Sheets and choose **File → Save as Google Sheets** if it is still an Excel file. Keep the **Daily Reports** tab and the headers in its first row. Create a private sheet for this workflow.
2. In n8n, open **Write Google Sheet** and create or select a **Google Sheets OAuth2 API** credential. This self-hosted instance uses a Google Cloud OAuth client. Enable the Sheets and Drive APIs, create a **Web application** OAuth client with the exact redirect URL displayed in n8n, then enter the client ID and secret in n8n. Select **Sign in with Google** and save the connection. [n8n Google connection setup](https://docs.n8n.io/integrations/builtin/credentials/google/oauth-single-service/)
3. In **Write Google Sheet**, replace `REPLACE_WITH_REPORT_SHEET_ID` in the URL with your spreadsheet ID. The formatter targets `gid=0`, the **Daily Reports** tab in the supplied workbook. Add **Gemini review** as the last header, after **Report ID**, if it is missing. Keep the headers in the supplied order.
4. Click **Execute workflow**. After **Write Google Sheet** gets a green check, open or refresh the spreadsheet. Select **Open review** under **Gemini review** to see the HTML for that execution. Each run appends a row, even if the report date already appears. A missing comparison appears as a blank cell.

### Read orders from Google Sheets

Use `examples/orders.csv` as the column template. Keep all source history in an `Orders` tab. Connect Google Sheets in n8n using its OAuth credential, select it on **Read complete order sheet**, replace `REPLACE_WITH_SPREADSHEET_ID`, and select the intended tab. The node uses **Get Row(s)** with no filter. Ensure all source records are returned. No Google credentials are needed by the Python service.

The workflow groups item rows in the service, validates the full batch, then saves report results in SQLite. It does not write back to the source sheet. The PDF permits either a reporting database or Google Sheets as the destination. [Google Sheets node documentation](https://docs.n8n.io/integrations/builtin/app-nodes/n8n-nodes-base.googlesheets/sheet-operations/).

## 5. Optional AI analysis

For Gemini, set `AI_PROVIDER=gemini` and put your Google AI Studio key in `GEMINI_API_KEY` in your private `.env` or environment. To use a mounted secret, set `GEMINI_API_KEY_FILE` to the path inside the analytics container and leave `GEMINI_API_KEY` empty. `GEMINI_MODEL` defaults to `gemini-3.1-flash-lite`. [Google AI Studio API keys](https://aistudio.google.com/apikey) · [Gemini model capabilities](https://aistudio.google.com/docs/models/gemini-3.1-flash-lite)

For a local test, load your private `.env` into the shell as shown above, then run:

```sh
python3 -m aaplaswad demo --with-ai --output-dir demo-output/gemini
```

For Compose, run `docker compose up -d --build analytics` after editing `.env`. n8n already calls the same report API and needs no Gemini credential or workflow changes. Restart the Python service if it runs directly. With `AI_PROVIDER=auto`, a Gemini key selects Gemini. Otherwise, set `OPENAI_API_KEY` and `OPENAI_MODEL` for OpenAI Responses. Use `AI_PROVIDER=rules` to disable provider calls.

Only aggregate metrics, product names, alert facts and selected dated history are sent. Customer identifiers, order identifiers, phone numbers and raw orders are excluded. Keep sensitive information out of product names and check the data terms for the tier you use before connecting real orders. OpenAI requests set `store=false`.

The API response must contain the expected fields and cite only supplied source IDs. Invalid, refused, timed-out or unavailable responses fall back to a rule-based analysis. The model can still produce an inaccurate narrative despite valid citations; totals and alerts remain deterministic. Source-based causal uncertainty is explicitly retained.

## 6. Optional WhatsApp owner delivery

The default is `WHATSAPP_ENABLED=false`, which creates a preview in the outbox and sends nothing. To enable delivery after testing, supply:

- `WHATSAPP_ACCESS_TOKEN`: a valid business messaging token.
- `WHATSAPP_PHONE_NUMBER_ID`: the sender's numeric phone-number ID.
- `WHATSAPP_OWNER_NUMBER`: the authorized owner's recipient number in international digits, without `+`.
- `WHATSAPP_API_VERSION`: a Graph API version supported by your Meta app, for example the form `vNN.0`; select an actual version rather than copying the placeholder.
- `WHATSAPP_TEMPLATE_NAME` and `WHATSAPP_TEMPLATE_LANGUAGE`: an approved text-body template and its exact language code.
- `WHATSAPP_ENABLED=true` only when ready to send real owner messages.

Configure the template with **seven positional body variables**, in this exact order:

1. Business date.
2. Revenue including currency.
3. Completed order count.
4. Cancelled order count.
5. Leading product name.
6. Threshold alert summary, or `No threshold alerts`.
7. Recommended actions.

Example body to adapt and submit for Meta's approval:

```text
AaplaSwad daily review for {{1}}.
Revenue: {{2}}. Completed orders: {{3}}. Cancelled: {{4}}.
Leading product: {{5}}.
Alerts: {{6}}.
Suggested actions: {{7}}.
```

Use a template without additional header, button or media parameters unless you extend the adapter. Template approval/category eligibility is determined by Meta. [Meta's template request example](https://www.postman.com/meta/whatsapp-business-platform/request/o65u5m5/send-message-template-text).

Both n8n branches send one consolidated owner report; the alert branch marks it for review. They do not send duplicate routine and alert messages. A provider response with a message ID means **accepted**, not confirmed delivery. Delivery/read webhooks are not implemented.

## 7. Promotion preview

The example starts unapproved and is expected to fail. After an owner actually approves a campaign, set `approved` to JSON `true`, provide `approved_by`, and select the approved template name, then run:

```sh
python3 -m aaplaswad promotion-preview examples/promotion.json
```

Only customers with boolean `marketing_opt_in=true`, a past timezone-aware opt-in timestamp and no opt-out timestamp are included. Conflicting consent records are rejected. This command creates an audience preview and sends **zero** messages. Approval and consent inputs must originate from your trusted business records; they are not authenticated customer signatures.
