import copy
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

from aaplaswad.api import make_server
from aaplaswad.config import Settings
from aaplaswad.demo import nightly_sample_data, sample_data
from aaplaswad.integrations import IntegrationError
from aaplaswad.reporting import html_report
from aaplaswad.service import Service, promotion_audience
from aaplaswad.validation import ValidationError


class ProjectTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.settings = Settings(database=str(Path(self.temp.name) / "test.sqlite3"), api_token="a-test-token-at-least-24-characters")
        self.service = Service(self.settings)
        self.source = sample_data()
        self.service.store.ingest(self.source)

    def test_daily_business_metrics_and_comparisons(self):
        report = self.service.run("2026-12-02")
        metrics = report["metrics"]
        self.assertEqual(metrics["revenue_minor"], 32000)
        self.assertEqual(metrics["revenue"], "320.00")
        self.assertEqual(metrics["average_order_value"], "160.00")
        self.assertEqual((metrics["total_orders"], metrics["completed_orders"], metrics["cancelled_orders"], metrics["pending_orders"]), (4, 2, 1, 1))
        self.assertEqual((metrics["new_customers"], metrics["repeat_customers"]), (1, 1))
        self.assertEqual(metrics["cancellation_rate_percent"], 25.0)
        self.assertEqual(metrics["top_products"][0]["product_name"], "Vada Pav")
        self.assertEqual(report["comparisons"]["previous_day"]["revenue_change_percent"], -54.29)
        self.assertEqual(report["comparisons"]["previous_week"]["revenue_change_percent"], -46.67)
        self.assertEqual(len(report["alerts"]), 4)

    def test_duplicate_imports_do_not_inflate_revenue(self):
        self.source["orders"].append(copy.deepcopy(self.source["orders"][-4]))
        result = self.service.store.ingest(self.source)
        self.assertEqual(result["duplicate_orders"], 1)
        self.assertEqual(result["inserted"], 0)
        self.assertEqual(self.service.run("2026-12-02")["metrics"]["revenue_minor"], 32000)

    def test_conflicting_duplicates_reject_entire_batch(self):
        duplicate = copy.deepcopy(self.source["orders"][0])
        duplicate["status"] = "cancelled"
        self.source["orders"].append(duplicate)
        self.source["orders"][1]["items"][0]["quantity"] = 100
        with self.assertRaises(ValidationError):
            self.service.store.ingest(self.source)
        self.assertEqual(self.service.run("2026-11-25")["metrics"]["revenue"], "600.00")

    def test_money_and_quantity_validation(self):
        for invalid in ("NaN", "Infinity", "-1", "1.001", True):
            source = copy.deepcopy(self.source)
            source["orders"][0]["items"][0]["unit_price"] = invalid
            with self.subTest(invalid=invalid), self.assertRaises(ValidationError):
                self.service.store.ingest(source)
        for invalid in ("NaN", 1.5, 0, True):
            source = copy.deepcopy(self.source)
            source["orders"][0]["items"][0]["quantity"] = invalid
            with self.subTest(quantity=invalid), self.assertRaises(ValidationError):
                self.service.store.ingest(source)

    def test_timezone_boundary_and_naive_timestamp_rejection(self):
        order = copy.deepcopy(self.source["orders"][0])
        order.update(order_id="boundary", order_date="2026-12-02T20:00:00Z")
        self.service.store.ingest({"orders": [order]})
        self.assertEqual(self.service.run("2026-12-03")["metrics"]["revenue"], "60.00")
        order["order_date"] = "2026-12-03T01:00:00"
        with self.assertRaises(ValidationError):
            self.service.store.ingest({"orders": [order]})

    def test_repeated_same_day_customer_is_counted_once_as_new(self):
        order = copy.deepcopy(self.source["orders"][-3])
        order["order_id"] = "second-purchase-today"
        self.service.store.ingest({"orders": [order]})
        result = self.service.run("2026-12-02")["metrics"]
        self.assertEqual((result["new_customers"], result["repeat_customers"]), (1, 1))

    def test_uncovered_day_is_not_reported_as_zero(self):
        with self.assertRaises(ValidationError):
            self.service.run("2026-12-03")

    def test_explicit_empty_day_and_zero_baseline(self):
        self.service.store.ingest({"orders": [], "covered_dates": ["2026-12-03", "2026-12-04"]})
        empty = self.service.run("2026-12-03")
        self.assertEqual(empty["metrics"]["revenue"], "0.00")
        self.assertEqual(empty["comparisons"]["previous_day"]["revenue_change_percent"], -100.0)
        zero_baseline = self.service.run("2026-12-04")
        self.assertIsNone(zero_baseline["comparisons"]["previous_day"]["revenue_change_percent"])
        self.assertFalse(zero_baseline["comparisons"]["previous_week"]["available"])

    def test_status_updates_create_new_report_revision(self):
        before = self.service.run("2026-12-02")
        self.source["orders"][-4]["status"] = "cancelled"
        self.service.store.ingest(self.source)
        after = self.service.run("2026-12-02")
        self.assertNotEqual(before["id"], after["id"])
        self.assertEqual(after["metrics"]["revenue"], "200.00")
        self.assertEqual(self.service.store.report(before["id"])["metrics"]["revenue"], "320.00")

    def test_reports_and_dry_run_deliveries_are_idempotent(self):
        report = self.service.run("2026-12-02")
        self.assertEqual(report, self.service.run("2026-12-02"))
        first = self.service.deliver(report["id"], "alert")
        second = self.service.deliver(report["id"], "routine")
        self.assertEqual(first, second)
        self.assertEqual(first["status"], "dry_run")
        self.assertEqual(len(self.service.deliveries()), 1)

    def test_sheet_rows_group_items_and_deduplicate_identical_lines(self):
        base = {"order_id": "sheet-1", "customer_id": "sheet-customer", "order_date": "2026-12-05",
                "status": "completed", "item_id": "a", "product_id": "tea", "product_name": "Tea",
                "quantity": "2", "unit_price": "12.25"}
        second = {**base, "item_id": "b", "product_id": "pav", "product_name": "Pav", "quantity": "1", "unit_price": "10.10"}
        self.service.store.ingest({"rows": [base, base, second]})
        report = self.service.run("2026-12-05")
        self.assertEqual(report["metrics"]["revenue"], "34.60")
        self.assertEqual(report["metrics"]["total_orders"], 1)
        with self.assertRaises(ValidationError):
            self.service.store.ingest({"rows": [base, {**base, "quantity": "5"}]})

    def test_history_prioritizes_comparison_dates_and_excludes_future(self):
        report = self.service.run("2026-12-02")
        ids = [entry["source_id"] for entry in report["history"]]
        self.assertEqual(ids[:2], ["daily:2026-12-01", "daily:2026-11-25"])
        self.assertTrue(all(entry["metrics"]["date"] < report["date"] for entry in report["history"]))

    def test_history_is_bounded(self):
        days = [(date(2026, 12, 2) - timedelta(days=offset)).isoformat() for offset in range(1, 120)]
        self.service.store.ingest({"orders": [], "covered_dates": days})
        report = self.service.run("2026-12-02")
        self.assertEqual(len(report["history"]), 14)

    def test_ai_receives_only_aggregate_evidence_and_validates_citations(self):
        service = Service(replace(self.settings, openai_key="test-key", openai_model="configured-model"))
        analysis = {"summary": "Revenue declined.", "actions": ["Review cancellations."],
                    "source_ids": ["daily:2026-12-02"], "limitations": ["Cause is unknown."]}
        response = {"output": [{"type": "message", "content": [{"type": "output_text", "text": json.dumps(analysis)}]}]}
        with patch("aaplaswad.integrations.post_json", return_value=response) as request:
            report = service.run("2026-12-02")
            self.assertEqual(report["analysis"]["mode"], "openai")
            payload = request.call_args.args[2]
            self.assertNotIn("customer_id", payload["input"])
            self.assertNotIn("C001", payload["input"])
            self.assertFalse(payload["store"])

    def test_ai_timeout_and_invalid_citations_fall_back(self):
        for mode in ("timeout", "citation", "malformed"):
            service = Service(replace(self.settings, openai_key="test-key", openai_model=mode))
            analysis = {"summary": "Invented", "actions": [], "source_ids": ["daily:2099-01-01"], "limitations": []}
            response = {"output": [{"type": "message", "content": [{"type": "output_text", "text": json.dumps(analysis)}]}]}
            if mode == "malformed":
                response = {"output": None}
            with patch("aaplaswad.integrations.post_json", side_effect=IntegrationError("timeout") if mode == "timeout" else None,
                       return_value=response):
                report = service.run("2026-12-02")
                self.assertEqual(report["analysis"]["mode"], "rules")

    def test_gemini_receives_aggregate_evidence_and_ignores_thought_parts(self):
        service = Service(replace(self.settings, gemini_key="test-gemini-key", openai_key="test-openai-key",
                                  openai_model="configured-model"))
        analysis = {"summary": "Revenue declined.", "actions": ["Review cancellations."],
                    "source_ids": ["daily:2026-12-02", "daily:2026-12-01"], "limitations": ["Cause is unknown."]}
        response = {"candidates": [{"finishReason": "STOP", "content": {"parts": [
            {"text": "Internal reasoning", "thought": True}, {"text": json.dumps(analysis)},
        ]}}]}
        with patch("aaplaswad.integrations.post_json", return_value=response) as request:
            report = service.run("2026-12-02")
            self.assertEqual(report["analysis"]["mode"], "gemini")
            self.assertEqual(report["analysis"]["source_ids"], analysis["source_ids"])
            url, token, payload = request.call_args.args
            self.assertEqual(url, "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.1-flash-lite:generateContent")
            self.assertEqual(token, "test-gemini-key")
            self.assertEqual(request.call_args.kwargs["auth_header"], "x-goog-api-key")
            self.assertEqual(payload["generationConfig"]["responseMimeType"], "application/json")
            evidence = payload["contents"][0]["parts"][0]["text"]
            self.assertNotIn("customer_id", evidence)
            self.assertNotIn("C001", evidence)
            self.assertEqual(json.loads(evidence)["metrics"]["revenue"], "320.00")
            self.assertEqual(service.run("2026-12-02"), report)
            request.assert_called_once()

    def test_gemini_failure_stays_on_rules_even_if_openai_is_configured(self):
        service = Service(replace(self.settings, ai_provider="gemini", gemini_key="test-gemini-key",
                                  openai_key="test-openai-key", openai_model="configured-model"))
        for index, response in enumerate(({"candidates": []}, {"candidates": [{"finishReason": "MAX_TOKENS"}]})):
            with self.subTest(response=response), patch("aaplaswad.integrations.post_json", return_value=response) as request:
                distinct_service = Service(replace(service.settings, gemini_model=f"gemini-test-{index}"))
                report = distinct_service.run("2026-12-02")
                self.assertEqual(report["analysis"]["mode"], "rules")
                self.assertIn("Gemini response failed validation", report["analysis"]["limitations"][-1])
                request.assert_called_once()

    def live_service(self):
        return Service(replace(self.settings, whatsapp_enabled=True, whatsapp_token="test-secret",
                               whatsapp_phone_id="123456", whatsapp_owner="919876543210",
                               whatsapp_version="v27.0", whatsapp_template="daily_report"))

    def test_live_delivery_uses_template_and_deduplicates(self):
        service = self.live_service()
        report = service.run("2026-12-02")
        with patch("aaplaswad.integrations.post_json", return_value={"messages": [{"id": "wamid.test"}]}) as request:
            delivered = service.deliver(report["id"])
            service.deliver(report["id"])
            self.assertEqual(request.call_count, 1)
            self.assertEqual(delivered["status"], "accepted")
            payload = request.call_args.args[2]
            self.assertEqual(payload["type"], "template")
            self.assertEqual(len(payload["template"]["components"][0]["parameters"]), 7)

    def test_concurrent_delivery_requests_only_send_once(self):
        service = self.live_service()
        report = service.run("2026-12-02")
        with patch("aaplaswad.integrations.post_json", return_value={"messages": [{"id": "wamid.concurrent"}]}) as request:
            with ThreadPoolExecutor(max_workers=8) as pool:
                results = list(pool.map(lambda _: service.deliver(report["id"]), range(8)))
            self.assertEqual(request.call_count, 1)
            self.assertEqual(len({result["id"] for result in results}), 1)
            self.assertEqual(service.deliver(report["id"])["status"], "accepted")

    def test_uncertain_send_requires_reconciliation_before_retry(self):
        service = self.live_service()
        report = service.run("2026-12-02")
        with patch("aaplaswad.integrations.post_json", side_effect=IntegrationError("timeout")) as request:
            delivery = service.deliver(report["id"])
            self.assertEqual(delivery["status"], "unknown")
            service.deliver(report["id"])
            self.assertEqual(request.call_count, 1)
        service.reconcile_delivery(delivery["id"], "retry_allowed", "Verified no message accepted in provider logs")
        with patch("aaplaswad.integrations.post_json", return_value={"messages": [{"id": "wamid.retry"}]}) as request:
            self.assertEqual(service.deliver(report["id"])["status"], "accepted")
            self.assertEqual(request.call_count, 1)

    def test_unconfigured_live_delivery_fails_before_network(self):
        service = Service(replace(self.settings, whatsapp_enabled=True))
        report = service.run("2026-12-02")
        with patch("aaplaswad.integrations.post_json") as request, self.assertRaises(IntegrationError):
            service.deliver(report["id"])
        request.assert_not_called()

    def test_promotions_require_owner_approval_and_current_opt_in(self):
        campaign = {"campaign_id": "summer", "approved": True, "approved_by": "owner", "template_name": "offer"}
        customers = [{"customer_id": "yes", "marketing_opt_in": True, "opted_in_at": "2026-01-01T00:00:00Z"},
                     {"customer_id": "no", "marketing_opt_in": False},
                     {"customer_id": "string", "marketing_opt_in": "true", "opted_in_at": "2026-01-01"},
                     {"customer_id": "revoked", "marketing_opt_in": True, "opted_in_at": "2026-01-01", "opted_out_at": "2026-02-01"}]
        result = promotion_audience(campaign, customers)
        self.assertEqual(result["eligible_customer_ids"], ["yes"])
        self.assertEqual(result["messages_sent"], 0)
        with self.assertRaises(ValidationError):
            promotion_audience({**campaign, "approved": False}, customers)

    def test_conflicting_consent_and_future_opt_in_are_rejected(self):
        campaign = {"campaign_id": "offer", "approved": True, "approved_by": "owner", "template_name": "offer"}
        customer = {"customer_id": "customer", "marketing_opt_in": True, "opted_in_at": "2026-01-01T00:00:00Z"}
        with self.assertRaises(ValidationError):
            promotion_audience(campaign, [customer, {**customer, "marketing_opt_in": False}])
        with self.assertRaises(ValidationError):
            promotion_audience(campaign, [{**customer, "opted_in_at": "2099-01-01T00:00:00Z"}])

    def test_html_escapes_source_content(self):
        report = self.service.run("2026-12-02")
        report["analysis"]["summary"] = "<script>alert(1)</script>"
        rendered = html_report(report)
        self.assertNotIn("<script>", rendered)
        self.assertIn("&lt;script&gt;", rendered)

    def test_api_auth_import_run_deliver_and_invalid_input(self):
        exports = Path(self.temp.name) / "reviews"
        httpd = make_server(replace(self.settings, report_export_directory=str(exports)), port=0)
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        base = f"http://127.0.0.1:{httpd.server_port}"

        def request(path, body=None, authenticated=True):
            headers = {"Content-Type": "application/json"}
            if authenticated:
                headers["Authorization"] = f"Bearer {self.settings.api_token}"
            outgoing = urllib.request.Request(base + path, data=json.dumps(body).encode() if body is not None else None, headers=headers)
            with urllib.request.urlopen(outgoing, timeout=5) as response:
                return json.load(response)

        self.assertEqual(request("/health", authenticated=False)["status"], "ok")
        with self.assertRaises(urllib.error.HTTPError) as raised:
            request("/v1/reports", authenticated=False)
        self.assertEqual(raised.exception.code, 401)
        raised.exception.close()
        with self.assertRaises(urllib.error.HTTPError) as raised:
            request("/v1/demo/seed", {})
        self.assertEqual(raised.exception.code, 404)
        raised.exception.close()
        self.assertEqual(request("/v1/orders/import", self.source)["inserted"], 0)
        report = request("/v1/reports/run", {"date": "2026-12-02"})
        self.assertEqual(report["metrics"]["revenue"], "320.00")
        self.assertFalse(exports.exists())
        export_body = {"date": report["date"], "export_html": True}
        first_export = request("/v1/reports/run", export_body)["html_export"]
        second_export = request("/v1/reports/run", export_body)["html_export"]
        self.assertNotEqual(first_export["filename"], second_export["filename"])
        self.assertTrue((exports / first_export["filename"]).is_file())
        latest = (exports / "latest.html").read_text(encoding="utf-8")
        self.assertEqual(latest, (exports / second_export["filename"]).read_text(encoding="utf-8"))
        self.assertIn("INR 320.00", latest)
        self.assertIn("Generated ", latest)
        self.assertEqual(request("/v1/deliveries", {"report_id": report["id"]})["status"], "dry_run")
        self.assertEqual(len(request("/v1/reports")["reports"]), 1)
        with self.assertRaises(urllib.error.HTTPError) as raised:
            request("/v1/reports/run", {"date": "invalid"})
        self.assertEqual(raised.exception.code, 400)
        raised.exception.close()

    def test_api_requires_strong_token(self):
        with self.assertRaises(ValueError):
            make_server(replace(self.settings, api_token=""), port=0)

    def test_review_links_open_distinct_archives_and_keep_api_private(self):
        exports = Path(self.temp.name) / "linked-reviews"
        settings = replace(self.settings, report_export_directory=str(exports), dummy_orders_enabled=True,
                           report_review_port=5681)
        httpd = make_server(settings, port=0)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        base = f"http://127.0.0.1:{httpd.server_port}"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {settings.api_token}"}
        links = []
        for attempt in range(2):
            request = urllib.request.Request(base + "/v1/reports/run", headers=headers,
                                               data=b'{"date":"2026-12-02","export_html":true}')
            with urllib.request.urlopen(request, timeout=5) as response:
                export = json.load(response)["html_export"]
            path = "/reviews/" + export["filename"]
            self.assertEqual(export["url"], "http://localhost:5681" + path)
            links.append(path)
            with urllib.request.urlopen(base + path, timeout=5) as response:
                self.assertEqual(response.headers.get_content_type(), "text/html")
                self.assertEqual(response.read(), (exports / export["filename"]).read_bytes())
        self.assertNotEqual(*links)
        with self.assertRaises(urllib.error.HTTPError) as missing_review:
            urllib.request.urlopen(base + "/reviews/latest.html", timeout=5)
        self.assertEqual(missing_review.exception.code, 404)
        missing_review.exception.close()
        with self.assertRaises(urllib.error.HTTPError) as unauthorized:
            urllib.request.urlopen(base + "/v1/reports", timeout=5)
        self.assertEqual(unauthorized.exception.code, 401)
        unauthorized.exception.close()

    def test_nightly_dummy_orders_keep_the_same_history_without_duplicate_sales(self):
        first = nightly_sample_data("2026-12-02")
        second = nightly_sample_data("2026-12-03")
        self.service.store.ingest(first)
        before = self.service.run("2026-12-02")
        self.assertNotEqual(before["metrics"]["total_orders"], 0)
        self.assertTrue(before["comparisons"]["previous_week"]["available"])
        result = self.service.store.ingest(second)
        self.assertEqual(result["updated"], 0)
        self.assertEqual(result["inserted"], sum(order["order_date"] == "2026-12-03" for order in second["orders"]))
        self.assertEqual(before, self.service.run("2026-12-02"))

    def test_dummy_source_disallows_live_whatsapp(self):
        with self.assertRaises(ValueError):
            replace(self.settings, dummy_orders_enabled=True, whatsapp_enabled=True)

    def test_existing_database_cannot_silently_change_currency_or_timezone(self):
        for change in ({"currency": "USD"}, {"timezone": "UTC"}):
            with self.subTest(change=change), self.assertRaises(ValidationError):
                Service(replace(self.settings, **change))

    def test_n8n_workflow_graphs(self):
        directory = Path(__file__).resolve().parents[1] / "n8n"
        workflows = list(directory.glob("*.json"))
        self.assertEqual({path.name for path in workflows}, {"nightly-database.json", "nightly-google-sheets.json",
                                                           "nightly-dummy-gemini.json", "manual-google-sheets-report.json"})
        for path in workflows:
            workflow = json.loads(path.read_text())
            names = {node["name"] for node in workflow["nodes"]}
            self.assertEqual(len(names), len(workflow["nodes"]))
            self.assertFalse(workflow["active"])
            self.assertEqual(workflow["settings"]["timezone"], "Asia/Kolkata")
            for source, connection_types in workflow["connections"].items():
                self.assertIn(source, names)
                for branches in connection_types.values():
                    for branch in branches:
                        for destination in branch:
                            self.assertIn(destination["node"], names)


if __name__ == "__main__":
    unittest.main()
