# Specification and implementation decisions

## Source

- File: **AI_project.pdf**, two pages.
- Title: **AaplaSwad: AI Powered Daily Sales and Business Analytics**.
- Subtitle: **Agentic Workflow Proposal | Built using n8n and AI**.
- [Original Google Drive file](https://drive.google.com/file/d/11jS2wgNHKdevGEPVDvovH_ZIJ3GTJ-Zo/view).
- Retrieved through the supported browser's rendered Google Drive document viewer on 2026-12-03; both pages were available as text. The ordinary web reader failed and the Drive plugin was not installed. Browser access succeeded without sign-in. The original binary download timed out; this project preserves the requirements below rather than claiming to include the PDF.
- The user explicitly confirmed **Follow this specification** after the analytics-versus-document-RAG distinction was identified.

## Requirements recovered from the two pages

Small food businesses need consistent reporting of revenue, popular products, repeat customers, cancellations and sales changes. The proposed agent collects order records, calculates metrics, reviews historical performance, routes actions by thresholds, sends the owner a WhatsApp report, and saves the results for future comparisons.

| Proposal step | Required behavior | Implementation |
| --- | --- | --- |
| 1. Start workflow | Automatic nightly n8n Schedule Trigger | Both workflow exports schedule 00:10 in Asia/Kolkata, reporting the previous completed day |
| 2. Collect order data | Database or Google Sheets records with orders, items, products, customer IDs, dates, amounts and statuses | SQLite source plus JSON/CSV imports; Google Sheets workflow reads the full order sheet and imports grouped lines |
| 3. Validate and calculate | Check records, handle duplicates, separate completed/cancelled orders, compute revenue, products and new/repeat customers | Atomic validation, integer money arithmetic, explicit statuses, unique customer classification |
| 4. Review performance | AI agent compares calculated metrics and history, identifies supported trends and suggested actions | Optional Gemini or OpenAI structured analysis with historical sources and a deterministic fallback |
| 5. Choose actions | IF/Switch decisions using configured sales/cancellation thresholds, possible promotions | Deterministic threshold rules, n8n IF routing, owner-review recommendations; approval-gated audience preview |
| 6. Send report and alerts | Persist report and send owner WhatsApp messages; promotions only under approved rules and opt-in | SQLite report storage and WhatsApp template adapter; opt-in and approval checks for promotional previews |
| 7. Save comparison results | Store validated metrics for yesterday and previous-week comparisons | Immutable report snapshots and current source-based day/week comparisons |

The proposal allocates planning/research, development/implementation and integration/improvement across three team members, with overlapping responsibilities. The delivered modules and documentation support that division without assigning actual people.

The proposal expects routine collection, calculations, AI review, rule routing and owner reporting to run automatically after setup. Invalid/unavailable source data requires review. New campaigns require owner approval unless already authorized. The implementation stops on source errors and uncertain delivery, and never automatically sends customer campaigns.

## Explicit implementation choices

- Business timezone defaults to Asia/Kolkata and currency to INR; both are configurable. All money has two decimal places.
- Reports run shortly after midnight, covering yesterday. The proposal gives no exact time.
- Sales-drop threshold: 20% against yesterday or the same weekday a week earlier. Cancellation threshold: 15% of all orders. Increase threshold: 10 percentage points over yesterday. These defaults are examples, not business-approved policy.
- New/repeat customer metrics count unique customers with completed orders, not order frequency within the same day.
- Unit prices are realized item prices; revenue is quantity multiplied by price for completed orders only. There is no separate order-total allocation.
- Historical retrieval prioritizes yesterday, last week, same weekdays and recent covered days, capped at 14 sources over 90 days. Evidence is source-recomputable and identified by `daily:YYYY-MM-DD`.
- AI does not calculate authoritative totals, choose recipients, alter thresholds, authorize campaigns or execute tools.
- The specification permits database persistence instead of updating Google Sheets; SQLite is the reporting destination here.
- Customer campaign sending, arbitrary vector-document chat and enterprise deployment are not implemented requirements. The approved audience preview makes the promotion approval/consent boundary executable.

## Reference documentation used

- [n8n Schedule Trigger](https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.scheduletrigger/): scheduling, publication, timezone.
- [n8n workflow imports](https://docs.n8n.io/workflows/export-import/): JSON export/import format.
- [n8n Google Sheets operations](https://docs.n8n.io/integrations/builtin/app-nodes/n8n-nodes-base.googlesheets/sheet-operations/): credentials and sheet selection.
- [n8n HTTP Request](https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.httprequest/): credential-based API calls.
- [OpenAI Responses API](https://developers.openai.com/api/reference/responses/overview): grounded generation adapter.
- [Gemini Generate Content API](https://aistudio.google.com/api-reference/generate-content/generate-content) supports the Gemini adapter.
- [Meta's WhatsApp template request example](https://www.postman.com/meta/whatsapp-business-platform/request/o65u5m5/send-message-template-text): approved-template message format.
