import argparse
import csv
import json
import sys
from dataclasses import replace
from pathlib import Path

from .api import make_server
from .config import Settings
from .demo import sample_data
from .integrations import IntegrationError
from .reporting import html_report, markdown_report
from .service import Service, promotion_audience
from .validation import ValidationError


def main():
    parser = argparse.ArgumentParser(description="AaplaSwad daily sales analytics")
    parser.add_argument("--db", help="SQLite database path")
    commands = parser.add_subparsers(dest="command", required=True)
    ingest = commands.add_parser("import", help="Import a complete JSON or CSV order batch")
    ingest.add_argument("file")
    ingest.add_argument("--covered-date", action="append", default=[])
    report = commands.add_parser("report", help="Generate or reuse a daily report")
    report.add_argument("--date", help="YYYY-MM-DD; defaults to yesterday in business timezone")
    report.add_argument("--format", choices=["json", "markdown", "html"], default="json")
    report.add_argument("--output")
    delivery = commands.add_parser("deliver", help="Deliver a report; dry-run unless enabled")
    delivery.add_argument("report_id")
    delivery.add_argument("--priority", choices=["routine", "alert"], default="routine")
    commands.add_parser("outbox", help="Inspect recent delivery attempts")
    reconcile = commands.add_parser("reconcile-delivery", help="Record an operator's provider-side verification")
    reconcile.add_argument("delivery_id")
    reconcile.add_argument("--outcome", choices=["accepted", "retry_allowed"], required=True)
    reconcile.add_argument("--note", required=True)
    reconcile.add_argument("--provider-id")
    promotion = commands.add_parser("promotion-preview")
    promotion.add_argument("file")
    server = commands.add_parser("serve")
    server.add_argument("--host", default="127.0.0.1")
    server.add_argument("--port", type=int, default=8000)
    demo = commands.add_parser("demo", help="Generate a report from synthetic orders")
    demo.add_argument("--date", default="2026-12-02")
    demo.add_argument("--output-dir", default="demo-output")
    demo.add_argument("--with-ai", action="store_true", help="Send only the sample aggregates to the configured AI provider")
    args = parser.parse_args()
    try:
        settings = Settings.from_env()
        if args.db:
            settings = replace(settings, database=args.db)
        if args.command == "demo":
            demo_database = "data/demo-ai.sqlite3" if args.with_ai else "data/demo.sqlite3"
            settings = replace(settings, database=args.db or demo_database,
                               ai_provider=settings.ai_provider if args.with_ai else "rules",
                               whatsapp_enabled=False, whatsapp_owner="", whatsapp_template="")
        if args.command == "serve":
            httpd = make_server(settings, args.host, args.port)
            print(f"AaplaSwad listening on http://{args.host}:{args.port}", flush=True)
            try:
                httpd.serve_forever()
            except KeyboardInterrupt:
                pass
            finally:
                httpd.server_close()
            return 0
        service = Service(settings)
        if args.command == "import":
            path = Path(args.file)
            with path.open(encoding="utf-8-sig", newline="") as source:
                payload = {"rows": list(csv.DictReader(source))} if path.suffix.lower() == ".csv" else json.load(source)
            if not isinstance(payload, dict):
                raise ValidationError("JSON input must be an object with orders or rows")
            payload["covered_dates"] = payload.get("covered_dates", []) + args.covered_date
            result = service.store.ingest(payload)
        elif args.command == "report":
            result = service.run(args.date)
            rendered = {"json": lambda value: json.dumps(value, indent=2, ensure_ascii=False),
                        "markdown": markdown_report, "html": html_report}[args.format](result)
            if args.output:
                Path(args.output).parent.mkdir(parents=True, exist_ok=True)
                Path(args.output).write_text(rendered, encoding="utf-8")
            else:
                print(rendered)
            return 0
        elif args.command == "deliver":
            result = service.deliver(args.report_id, args.priority)
        elif args.command == "outbox":
            result = service.deliveries()
        elif args.command == "reconcile-delivery":
            result = service.reconcile_delivery(args.delivery_id, args.outcome, args.note, args.provider_id)
        elif args.command == "promotion-preview":
            payload = json.loads(Path(args.file).read_text())
            result = promotion_audience(payload.get("campaign"), payload.get("customers"))
        elif args.command == "demo":
            source = sample_data(args.date)
            service.store.ingest(source)
            report = service.run(args.date)
            delivery = service.deliver(report["id"], "alert" if report["needs_alert"] else "routine")
            destination = Path(args.output_dir)
            destination.mkdir(parents=True, exist_ok=True)
            for filename, content in (("orders.json", json.dumps(source, indent=2)),
                                      ("report.json", json.dumps(report, indent=2)),
                                      ("report.html", html_report(report)),
                                      ("report.md", markdown_report(report)),
                                      ("delivery.json", json.dumps(delivery, indent=2))):
                (destination / filename).write_text(content, encoding="utf-8")
            result = {"report_id": report["id"], "revenue": report["metrics"]["revenue"],
                      "alerts": len(report["alerts"]), "delivery_status": delivery["status"],
                      "analysis_mode": report["analysis"]["mode"],
                      "output_directory": str(destination.resolve())}
            if args.with_ai and report["analysis"]["mode"] == "rules":
                result["analysis_status"] = report["analysis"]["limitations"][-1]
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0
    except (ValidationError, IntegrationError, ValueError, OSError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
