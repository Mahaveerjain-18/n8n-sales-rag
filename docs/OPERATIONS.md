# Operating the workflow

## Nightly routine

Reconcile the source day's orders before 00:10. Run exactly one selected source workflow. Check n8n's execution status, report revision, data coverage and delivery outbox. Configure your own n8n Error Workflow for operator notifications. An unavailable source or invalid batch must not be silently substituted with an empty day.

## Correcting source data

Correct the complete order at its source, reimport it, then regenerate that date. Status changes and changes to historical customer evidence can change reports. Recompute affected later dates where appropriate. Earlier immutable reports remain available for audit; they are not automatically rewritten. Sending a corrected revision can produce a new owner message because it is a different report ID.

The database retains source orders, coverage markers, report revisions and delivery attempts. Historical retrieval recalculates selected prior-day facts from the validated source, so later corrections are reflected in new reports. Old evidence remains frozen inside the report that originally used it.

## Delivery recovery

```sh
python3 -m aaplaswad outbox
```

`dry_run` means no network call. `accepted` means Meta returned a message ID, not a delivery receipt. `unknown` means the response was unavailable or invalid; the provider may already have accepted the message. `sending` can remain after a process crash.

Before changing an uncertain state, verify it in Meta's provider records. Once confirmed absent:

```sh
python3 -m aaplaswad reconcile-delivery DELIVERY_ID \
  --outcome retry_allowed \
  --note "Verified in provider logs that no message was accepted"
python3 -m aaplaswad deliver REPORT_ID
```

Or record an already accepted message:

```sh
python3 -m aaplaswad reconcile-delivery DELIVERY_ID \
  --outcome accepted --provider-id PROVIDER_MESSAGE_ID \
  --note "Verified provider acceptance after interrupted response"
```

Do not reconcile a send that is still executing; stop/wait for its worker first. This design favors avoiding duplicates over automatic retry. There is no guarantee of exactly-once delivery across the provider network. Audit notes remain in the outbox preview.

## AI failure and retry behavior

Missing AI settings use deterministic analysis. Provider timeouts, invalid schema or unsupported citations also fall back. A fallback report is saved and reused for identical evidence/configuration; the nightly workflow does not repeatedly charge for AI retries. A subsequent source/configuration change creates a new revision. For an operator-requested re-analysis of unchanged evidence, a new analysis-version feature would be needed; avoid deleting audit records merely to retry.

## Backups and deployment

Back up SQLite using its online backup API while running, or stop the service before copying the database together with any WAL files. In Compose, preserve both `analytics_data` and `n8n_data`; n8n's credential encryption material is in its persistent volume unless externally configured. Test restore procedures on a separate copy.

The Python HTTP service is intentionally small and local. For remote use, place it behind TLS and an authenticated, rate-limited reverse proxy, restrict network reachability to n8n, and add operational monitoring. The supplied Compose settings use loopback bindings and local HTTP; change n8n's secure-cookie setting and public URL settings for HTTPS deployment. Do not expose the demo configuration directly to the internet.

Protect `.env`, data volumes and backup files; the source database contains customer identifiers. AI prompts exclude those identifiers but include product names. Logs omit HTTP request bodies and credentials. Source strings are escaped in exported HTML reports.

## Performance and limitations

This implementation favors small-business clarity over warehouse scale. Each report reads the imported history through its target date and derives the necessary aggregates; retrieval is capped but source scanning is not indexed aggregation. API imports are capped at 5 MiB and nested order imports at 100,000 records. For large sources, add incremental extraction, materialized daily tables and a production application server.

No migrations framework, public dashboard, delivery webhook processing, inventory integration, refund model, customer campaign sender or external-database-specific connector is included. These are explicit extensions, not silently simulated integrations.
