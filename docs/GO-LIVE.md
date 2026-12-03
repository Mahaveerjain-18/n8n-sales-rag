# AaplaSwad live setup checklist

## Get the first report from real orders

For the AaplaSwad Android app, use the order system behind the app. The Play Store listing helps identify the app. Its order history comes from the admin dashboard, a database export, or a read-only backend API.

1. Ask the AaplaSwad app developer or administrator for an order export or the backend's order API documentation and a redacted example response. For a direct database connection, ask for the database type and the schema for orders, order items, and products. Read-only credentials can be configured once the route is known.
2. Export one complete business day and recent history. Include the previous day and the same weekday a week earlier for comparisons. Include as much earlier customer history as is available if repeat-customer figures matter. If the provider offers a choice, export item-level orders as CSV. An Excel export can be saved as CSV. JSON from an API also works after mapping the fields.
3. Check for order ID, order date or timestamp, status, customer ID, item ID, product ID or name, quantity, and price. Keep stable customer IDs and omit names, phone numbers, addresses, and payment details from the export. The [sample CSV](../examples/orders.csv) and [data contract](DATA.md) show the import format. Keep IDs as text if they include leading zeroes.
4. Reconcile the first report against the merchant dashboard for a complete day. Confirm the order statuses and date cutoff. The app calculates revenue from completed order lines, so compare with the same sales measure in the merchant dashboard and agree how discounts, taxes, refunds, delivery fees, and commissions should be treated before scheduling it.

Once the export matches the import format, a first actual report can run locally without external API credentials:

```sh
python3 -m aaplaswad import /path/to/orders.csv
python3 -m aaplaswad report --date YYYY-MM-DD --format html --output data/first-report.html
```

These commands run from the project folder. Use the date of a complete day in the export. Store real order exports and generated reports in a private location. Keep test and live databases separate.

## Activate each integration when ready

| What you want | What you need |
| --- | --- |
| Calculate a real report from an export | A CSV or JSON with completed and cancelled orders, line items, dates and identifiers. Python runs the report locally. |
| Pull real orders each night | The ordering provider's documented API, read-only account access or scheduled export. The exact credential and field mapping depend on the provider. If the only option is a manual download, someone needs to supply each new export. |
| Use Google Sheets as the nightly source | A spreadsheet URL and tab with the agreed columns. For self-hosted n8n, configure Google OAuth with a Google Cloud client ID and secret. n8n Cloud can use its managed Google sign-in. [n8n Google OAuth setup](https://docs.n8n.io/integrations/builtin/credentials/google/oauth-single-service/) |
| Run the workflow every night | An n8n instance and the analytics service on an always-on host. The included Docker Compose setup runs both on one machine. If hosted separately, the n8n instance needs an authenticated HTTPS route to the analytics service. |
| Add AI analysis | A Google AI Studio Gemini key in `GEMINI_API_KEY` with `AI_PROVIDER=gemini`. The default model is `gemini-3.1-flash-lite`. OpenAI remains an alternative, and metrics and threshold alerts also run without AI. [Gemini API keys](https://aistudio.google.com/docs/api-key) |
| Send WhatsApp reports to the owner | A Meta app with WhatsApp Business Cloud API access, an authorized sender phone-number ID, an access token, the owner's recipient number, a Graph API version, and an approved seven-variable message template. [Meta setup](https://developers.facebook.com/documentation/business-messaging/whatsapp/get-started) |

The `API_TOKEN` in [setup](SETUP.md) is generated locally for n8n to authenticate to the analytics service. It requires no account or purchase. Gemini, OpenAI, and WhatsApp credentials belong in the service's private environment settings. Google Sheets and ordering-provider credentials belong in n8n's Credentials screen. Enter them there to keep them private.

## Before enabling live delivery

Run one full import and report with WhatsApp in dry-run mode. Check its date, currency, order totals, revenue, cancellation count, and preview. Confirm when the order source settles for the day. The default schedule is 00:10 Asia/Kolkata for the previous day. Publish the nightly workflow once the expected data is available before that time. Add provider credentials for the features you want and enable WhatsApp only after confirming the owner recipient and template.

For an API feed, confirm how date filters, pagination, and later order changes work. Retrieve every page before importing the batch. Use stable IDs to reimport corrections and only mark a day as covered once the source confirms that the pull is complete. Confirm whether the report covers every restaurant in the app or a specific store if the backend serves multiple merchants.
