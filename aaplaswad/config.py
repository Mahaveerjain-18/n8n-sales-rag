import os
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo

DEFAULT_GEMINI_MODEL = "gemini-3.1-flash-lite"


@dataclass(frozen=True)
class Settings:
    database: str = "data/aaplaswad.sqlite3"
    timezone: str = "Asia/Kolkata"
    currency: str = "INR"
    sales_drop_percent: float = 20.0
    cancellation_rate_percent: float = 15.0
    cancellation_increase_points: float = 10.0
    api_token: str = ""
    openai_key: str = ""
    openai_model: str = ""
    whatsapp_enabled: bool = False
    whatsapp_token: str = ""
    whatsapp_phone_id: str = ""
    whatsapp_owner: str = ""
    whatsapp_version: str = ""
    whatsapp_template: str = ""
    whatsapp_language: str = "en"
    ai_provider: str = "auto"
    gemini_key: str = ""
    gemini_model: str = DEFAULT_GEMINI_MODEL
    dummy_orders_enabled: bool = False
    report_export_directory: str = ""
    report_review_port: int = 0

    def __post_init__(self):
        ZoneInfo(self.timezone)
        if self.ai_provider not in {"auto", "gemini", "openai", "rules"}:
            raise ValueError("AI_PROVIDER must be auto, gemini, openai or rules")
        if self.dummy_orders_enabled and self.whatsapp_enabled:
            raise ValueError("Disable live WhatsApp before enabling the dummy order source")
        if not 0 <= self.report_review_port <= 65535:
            raise ValueError("REPORT_REVIEW_PORT must be between 0 and 65535")
        if self.report_review_port and not (self.dummy_orders_enabled and self.report_export_directory):
            raise ValueError("Local review links require the isolated dummy-order service and REPORT_EXPORT_DIR")
        for value in (self.sales_drop_percent, self.cancellation_rate_percent,
                      self.cancellation_increase_points):
            if not 0 < value <= 100:
                raise ValueError("Alert thresholds must be greater than 0 and at most 100")

    @property
    def analysis_provider(self):
        if self.ai_provider != "auto":
            return self.ai_provider
        return "gemini" if self.gemini_key else "openai"

    @classmethod
    def from_env(cls):
        gemini_key = os.getenv("GEMINI_API_KEY", "")
        gemini_key_file = os.getenv("GEMINI_API_KEY_FILE")
        if not gemini_key and gemini_key_file:
            gemini_key = Path(gemini_key_file).read_text(encoding="utf-8").strip()
        return cls(
            database=os.getenv("DATABASE_PATH", "data/aaplaswad.sqlite3"),
            timezone=os.getenv("BUSINESS_TIMEZONE", "Asia/Kolkata"),
            currency=os.getenv("CURRENCY", "INR"),
            sales_drop_percent=float(os.getenv("SALES_DROP_PERCENT", "20")),
            cancellation_rate_percent=float(os.getenv("CANCELLATION_RATE_PERCENT", "15")),
            cancellation_increase_points=float(os.getenv("CANCELLATION_INCREASE_POINTS", "10")),
            api_token=os.getenv("API_TOKEN", ""),
            openai_key=os.getenv("OPENAI_API_KEY", ""),
            openai_model=os.getenv("OPENAI_MODEL", ""),
            whatsapp_enabled=os.getenv("WHATSAPP_ENABLED", "false").lower() == "true",
            whatsapp_token=os.getenv("WHATSAPP_ACCESS_TOKEN", ""),
            whatsapp_phone_id=os.getenv("WHATSAPP_PHONE_NUMBER_ID", ""),
            whatsapp_owner=os.getenv("WHATSAPP_OWNER_NUMBER", ""),
            whatsapp_version=os.getenv("WHATSAPP_API_VERSION", ""),
            whatsapp_template=os.getenv("WHATSAPP_TEMPLATE_NAME", ""),
            whatsapp_language=os.getenv("WHATSAPP_TEMPLATE_LANGUAGE", "en"),
            ai_provider=os.getenv("AI_PROVIDER", "auto").strip().lower(),
            gemini_key=gemini_key,
            gemini_model=os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL).strip() or DEFAULT_GEMINI_MODEL,
            dummy_orders_enabled=os.getenv("DUMMY_ORDERS_ENABLED", "false").lower() == "true",
            report_export_directory=os.getenv("REPORT_EXPORT_DIR", ""),
            report_review_port=int(os.getenv("REPORT_REVIEW_PORT", "0")),
        )
