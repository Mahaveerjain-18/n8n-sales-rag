# Verification record

Verified on 2026-12-03 with Python **3.14.5** on the development host and **n8n 2.44.6** with the Python 3.13 analytics container. The declared Python 3.11 minimum was not tested separately.

| Check | Result |
| --- | --- |
| `python3 -m unittest discover -s tests -v` | **30 tests passed**, final run 0.721 seconds |
| Loopback HTTP integration | Passed authentication, import, report generation, saved-report listing, dry-run delivery and invalid-date rejection |
| Offline demo | Passed; INR 320.00, 4 alerts, dry-run delivery, HTML/Markdown/JSON outputs |
| CSV CLI import and Markdown report | Passed; 2 orders, INR 160.00, one completed and one cancelled order |
| Unapproved promotion CLI | Correctly rejected with a nonzero exit code |
| Duplicate/concurrent sending | Passed; concurrent requests invoke the mocked provider once |
| Money, dates, coverage and revisions | Passed rounding, invalid input, timezone boundaries, missing/empty days and corrected-source revision checks |
| AI integration contract | Passed aggregate-only prompt, structured response, citation validation and fallback checks for Gemini and OpenAI with mocked provider transport |
| Live Gemini demo | Gemini 3.1 Flash-Lite returned structured analysis with dated evidence for the synthetic orders. The report kept INR 320.00 in revenue and four threshold alerts, and saved a WhatsApp dry run. The key was passed for the test and excluded from the project archive. |
| WhatsApp integration contract | Passed template construction, acceptance parsing, uncertain-send blocking and operator reconciliation with mocked transport |
| n8n exports | All three JSON files parsed. Node names, connections, inactive export status and configured timezone were validated. |
| Docker and n8n execution | Analytics image built and passed its health check. Each workflow imported into n8n with a local API credential. |
| Manual n8n database run | Imported synthetic orders, stored the INR 320.00 report with four alerts, and routed the result to a single dry-run alert. |
| Automatic n8n database run | Published an isolated copy on an accelerated schedule. The trigger stored a corrected INR 855.00 report and routed it to a dry-run routine delivery. The distributed workflow retains the 00:10 schedule. |
| Dedicated nightly dummy-order run | n8n seeded the dummy history, saved a Gemini 3.1 Flash-Lite report with 4 orders and INR 640.00, and saved one WhatsApp dry run. The workflow was published and confirmed active in the local instance at `http://localhost:5680`. |
| Compose configuration | `docker compose --env-file .env.example config --no-env-resolution --quiet` passed |
| Python compilation | Passed for application and tests before the final regression run; the final suite imported and executed the changed modules |

## Not exercised against live services

- **AaplaSwad app:** The live order source requires an admin export or documented read-only access to the app backend. No production orders were available during testing.
- **Google Sheets:** No connected business sheet or OAuth credential was supplied. The row ingestion path was tested locally; the exported Sheets node still needs its spreadsheet ID, tab and credential configured in n8n.
- **OpenAI:** No API key/model was supplied or used. Provider behavior was tested through mocked responses, including failure paths.
- **First overnight Gemini run:** The dedicated workflow was verified by immediate n8n execution and confirmed active on its nightly schedule. Its first 00:10 automatic execution was still pending at verification time.
- **WhatsApp:** No business token, sender ID, owner number, selected Graph API version or approved template was supplied. No live messages were sent. Provider acceptance does not prove recipient delivery; receipt webhooks are not implemented.
- **Production data:** All test and example records are synthetic. Business thresholds, data completeness and revenue definitions require validation against the owner's records before enabling nightly delivery.

## Files to review first

1. `examples/gemini-demo/report.html`: sample business report with live Gemini analysis.
2. `examples/demo/report.json`: calculated metrics, comparisons, alerts and cited history.
3. `examples/demo/delivery.json`: exact dry-run WhatsApp template preview.
4. `docs/SETUP.md`: live integration checklist and commands.
5. `docs/SPECIFICATION.md`: requirements recovered from the supplied Google Drive document.
