import hashlib
import json
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from . import integrations
from .analytics import alerts_for, comparisons, metrics, retrieve_history
from .storage import Store, now
from .validation import ValidationError, canonical, text


class Service:
    def __init__(self, settings):
        self.settings = settings
        self.store = Store(settings)

    def previous_business_day(self):
        return (datetime.now(ZoneInfo(self.settings.timezone)).date() - timedelta(days=1)).isoformat()

    def run(self, day=None):
        if day is None:
            day = self.previous_business_day()
        try:
            day = date.fromisoformat(day).isoformat()
        except (ValueError, TypeError) as error:
            raise ValidationError("date must be YYYY-MM-DD") from error
        orders, coverage = self.store.snapshot(day)
        if day not in coverage:
            raise ValidationError("No confirmed source coverage for this date. Import a complete day's orders "
                                  "or explicitly mark an empty day using covered_dates.")
        current = metrics(orders, day, self.settings.currency)
        compared = comparisons(orders, day, coverage, self.settings.currency)
        history = retrieve_history(orders, coverage, day, self.settings.currency)
        report = {"date": day, "timezone": self.settings.timezone, "metrics": current,
                  "comparisons": compared, "history": history,
                  "alerts": alerts_for(current, compared, self.settings)}
        report["needs_alert"] = bool(report["alerts"])
        fingerprint_data = {**report, "engine_version": 1,
                            "thresholds": [self.settings.sales_drop_percent, self.settings.cancellation_rate_percent,
                                           self.settings.cancellation_increase_points],
                            "ai_enabled": False, "ai_model": ""}
        if self.settings.analysis_provider == "gemini":
            fingerprint_data.update(ai_provider="gemini", ai_model=self.settings.gemini_model,
                                    ai_enabled=bool(self.settings.gemini_key))
        elif self.settings.analysis_provider == "openai":
            fingerprint_data.update(ai_model=self.settings.openai_model,
                                    ai_enabled=bool(self.settings.openai_key and self.settings.openai_model))
        fingerprint = hashlib.sha256(canonical(fingerprint_data).encode()).hexdigest()
        report.update(id=f"{day}-{fingerprint[:16]}", fingerprint=fingerprint, created_at=now())
        existing = self.store.report(report["id"])
        if existing:
            return existing
        report["analysis"] = integrations.analyze(report, self.settings)
        return self.store.save_report(report)

    def deliver(self, report_id, priority="routine"):
        report_id = text(report_id, "report_id")
        if priority not in {"routine", "alert"}:
            raise ValidationError("priority must be routine or alert")
        report = self.store.report(report_id)
        if not report:
            raise ValidationError("Report not found")
        settings = self.settings
        mode = "live" if settings.whatsapp_enabled else "dry_run"
        if settings.whatsapp_enabled:
            integrations.validate_whatsapp(settings)
        payload = integrations.whatsapp_payload(report, settings, priority)
        delivery_id = hashlib.sha256(canonical([report_id, mode, settings.whatsapp_owner,
                                               payload["template"]["name"]]).encode()).hexdigest()[:32]
        with self.store.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            existing = connection.execute("SELECT * FROM deliveries WHERE id=?", (delivery_id,)).fetchone()
            if existing and existing["status"] != "retry_allowed":
                return self.delivery_result(existing)
            status = "sending" if settings.whatsapp_enabled else "dry_run"
            connection.execute("INSERT INTO deliveries VALUES (?, ?, ?, ?, NULL, ?) ON CONFLICT(id) "
                               "DO UPDATE SET status=excluded.status, updated_at=excluded.updated_at", (
                                   delivery_id, report_id, status, canonical({"message": payload, "priority": priority}), now()))
        provider_id = None
        if settings.whatsapp_enabled:
            try:
                response = integrations.post_json(
                    f"https://graph.facebook.com/{settings.whatsapp_version}/{settings.whatsapp_phone_id}/messages",
                    settings.whatsapp_token, payload)
                provider_id = response["messages"][0]["id"]
                if not isinstance(provider_id, str) or not provider_id:
                    raise ValueError("Missing provider message ID")
                status = "accepted"
            except (integrations.IntegrationError, KeyError, IndexError, TypeError, ValueError):
                status = "unknown"
        with self.store.connect() as connection:
            connection.execute("UPDATE deliveries SET status=?, provider_id=?, updated_at=? WHERE id=?",
                               (status, provider_id, now(), delivery_id))
            row = connection.execute("SELECT * FROM deliveries WHERE id=?", (delivery_id,)).fetchone()
        return self.delivery_result(row)

    @staticmethod
    def delivery_result(row):
        return {"id": row["id"], "report_id": row["report_id"], "status": row["status"],
                "provider_id": row["provider_id"], "updated_at": row["updated_at"],
                "preview": json.loads(row["payload"])}

    def deliveries(self):
        with self.store.connect() as connection:
            return [self.delivery_result(row) for row in connection.execute(
                "SELECT * FROM deliveries ORDER BY updated_at DESC LIMIT 100")]

    def reconcile_delivery(self, delivery_id, outcome, note, provider_id=None):
        if outcome not in {"accepted", "retry_allowed"} or not isinstance(note, str) or not note.strip():
            raise ValidationError("Reconciliation requires accepted or retry_allowed and an audit note")
        if outcome == "accepted" and not provider_id:
            raise ValidationError("An accepted message requires its provider ID")
        with self.store.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute("SELECT * FROM deliveries WHERE id=?", (delivery_id,)).fetchone()
            if not row or row["status"] not in {"unknown", "sending"}:
                raise ValidationError("Only unknown or stuck sending deliveries can be reconciled")
            payload = json.loads(row["payload"])
            payload["reconciliation"] = {"note": note, "at": now(), "outcome": outcome}
            connection.execute("UPDATE deliveries SET status=?, provider_id=?, payload=?, updated_at=? WHERE id=?",
                               (outcome, provider_id, canonical(payload), now(), delivery_id))
        return {"id": delivery_id, "status": outcome}


def promotion_audience(campaign, customers):
    if not isinstance(campaign, dict) or campaign.get("approved") is not True or not campaign.get("approved_by"):
        raise ValidationError("Campaign requires explicit owner approval and approved_by")
    if not campaign.get("campaign_id") or not campaign.get("template_name"):
        raise ValidationError("Campaign requires campaign_id and an approved template_name")
    for field in ("campaign_id", "template_name", "approved_by"):
        text(campaign[field], field)
    if not isinstance(customers, list) or any(not isinstance(customer, dict) for customer in customers):
        raise ValidationError("customers must be a list of objects")
    records = {}
    eligible = set()
    for customer in customers:
        customer_id = text(customer.get("customer_id"), "customer_id")
        if customer_id in records and records[customer_id] != customer:
            raise ValidationError("Conflicting customer consent records; reconcile them before preview")
        records[customer_id] = customer
        if customer.get("marketing_opt_in") is True and not customer.get("opted_out_at"):
            try:
                opted_in = datetime.fromisoformat(customer["opted_in_at"].replace("Z", "+00:00"))
                if opted_in.tzinfo is None or opted_in > datetime.now(opted_in.tzinfo):
                    raise ValueError()
            except (KeyError, ValueError, TypeError, AttributeError) as error:
                raise ValidationError("Opted-in customers require a past timezone-aware opted_in_at timestamp") from error
            eligible.add(customer_id)
    return {"campaign_id": campaign["campaign_id"], "approved_by": campaign["approved_by"],
            "eligible_customer_ids": sorted(eligible), "eligible_count": len(eligible),
            "status": "audience_preview_only", "messages_sent": 0}
