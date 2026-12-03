# n8n-sales-rag — daily sales & metrics-RAG analytics (AaplaSwad)

A working implementation of **AI_project.pdf**, retrieved from the supplied Google Drive viewer on 3 December 2026. The user confirmed that this sales-analytics proposal is the intended specification. It describes a nightly n8n workflow, not a document-chat application. This project implements that workflow and retrieves historical business metrics to ground optional AI analysis.

## Run the offline demo

Python 3.11 or newer is required. The application and tests use only the Python standard library; no package install, API key, or internet connection is needed for the demo.

```sh
python3 -m aaplaswad demo
```

Run this from the project directory. It imports synthetic orders into `data/demo.sqlite3`, generates the report for **2026-12-02**, and writes `demo-output/report.html`, `report.md`, `report.json`, `orders.json`, and `delivery.json`. Open the HTML file in a browser. The demo runs offline by default and always keeps messaging in dry-run mode.

For a Gemini report, set `GEMINI_API_KEY` privately, select `AI_PROVIDER=gemini`, and run `python3 -m aaplaswad demo --with-ai --output-dir demo-output/gemini`. The console prints `analysis_mode` so you can tell which provider generated the report. See [AI setup](docs/SETUP.md#5-optional-ai-analysis) for the equivalent n8n configuration.

The [Gemini demo report](examples/gemini-demo/report.html) was generated with a live Gemini API call using the synthetic data.

Expected result: **INR 320.00 revenue**, 4 orders (2 completed, 1 cancelled, 1 pending), 1 new and 1 repeat customer, a 25% cancellation rate, and 4 configured alerts. Revenue is down 54.29% against the previous day and 46.67% against the same weekday last week.

## What is included

- Transactional JSON/CSV/Google Sheets ingestion; identical duplicates are collapsed, conflicting duplicates reject the batch.
- Completed-order revenue, product rankings, customer classification, cancellations, daily and weekly comparisons.
- SQLite source storage, dated evidence retrieval, immutable report revisions, and an auditable owner-message outbox.
- Optional Gemini or OpenAI analysis with cited evidence, no customer identifiers in the prompt, and deterministic fallback.
- Three importable n8n workflows for database orders, Google Sheets orders, or a nightly dummy-order demo with Gemini.
- WhatsApp Cloud API template delivery, disabled by default, with repeated-send protection and uncertain-send reconciliation.
- Owner-approved, opt-in-only promotional audience previews. Sending customer campaigns is intentionally outside this release.
- A local HTTP API, CLI, Docker setup, synthetic examples, and automated tests.

## Test

```sh
python3 -m unittest discover -s tests -v
```

The suite includes a temporary loopback HTTP server. Tests never call OpenAI or WhatsApp; provider tests replace the network transport and exercise real request construction and response handling.

## Use your own data

Start with the [live setup checklist](docs/GO-LIVE.md) to identify your order source, prepare an export, and see which credentials each feature requires.

```sh
python3 -m aaplaswad import examples/orders.csv
python3 -m aaplaswad report --date 2026-12-02 --format html --output data/report.html
```

An import is a declaration that the supplied dates contain complete source data. Import sufficient history to distinguish new from repeat customers. For a confirmed day with zero orders:

```json
{"orders": [], "covered_dates": ["2026-12-03"]}
```

Save that JSON and import it. Missing source coverage is an error, not a zero-sales day. See [data definitions](docs/DATA.md) before connecting real orders.

## Connect n8n and WhatsApp

Follow [setup](docs/SETUP.md) for API credentials, the Docker stack, Google Sheets, AI configuration, and the seven-variable owner-message template. [API documentation](docs/API.md) lists endpoints. [Operations](docs/OPERATIONS.md) covers corrections, recovery, backups, and delivery failures.

The API is a small, authenticated local service, not a hardened public web server. The Docker configuration binds ports to loopback. Review deployment guidance before exposing it remotely. Imported workflows are inactive until configured and published in n8n.

## Project map

| Location | Purpose |
| --- | --- |
| `aaplaswad/validation.py`, `storage.py` | Canonical orders, atomic imports, SQLite persistence |
| `aaplaswad/analytics.py`, `service.py` | Metrics, historical retrieval, report revisions, delivery state |
| `aaplaswad/integrations.py` | Gemini, OpenAI and WhatsApp adapters |
| `aaplaswad/api.py`, `__main__.py` | HTTP API and command line |
| `n8n/` | Importable database and Google Sheets workflows |
| `examples/` | Synthetic CSV, promotion input, and generated sample report |
| `tests/` | Functional, API, integration-contract, and workflow-graph checks |
| `docs/SPECIFICATION.md` | Retrieved requirements and implementation traceability |
| `docs/VERIFICATION.md` | Actual verification results and remaining live checks |

## Scope

SQLite is the implemented database source and reporting store. Other business databases can feed the same import API through n8n database nodes; they do not have bespoke connectors here. Retrieval selects dated structured facts, not vector embeddings or arbitrary uploaded documents. Profit, tax, discounts, refunds, inventory and verified causal diagnosis are not available from the specified sales inputs. Report limitations make those boundaries explicit.
