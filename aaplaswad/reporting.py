from datetime import datetime
from html import escape
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4
from zoneinfo import ZoneInfo


def markdown_report(report):
    metrics = report["metrics"]
    lines = [f"# AaplaSwad · {report['date']}", "",
             f"Revenue: {metrics['currency']} {metrics['revenue']}",
             f"Orders: {metrics['total_orders']} total · {metrics['completed_orders']} completed · "
             f"{metrics['cancelled_orders']} cancelled · {metrics['pending_orders']} pending",
             f"Customers: {metrics['new_customers']} new · {metrics['repeat_customers']} repeat",
             f"Cancellation rate: {metrics['cancellation_rate_percent']:.2f}%", "", "## Comparisons", ""]
    for label, compared in report["comparisons"].items():
        change = compared.get("revenue_change_percent")
        description = f"{change:+.2f}% revenue" if change is not None else "unavailable (missing coverage or zero baseline)"
        lines.append(f"- {label.replace('_', ' ').title()} ({compared['date']}): {description}")
    lines.extend(["", "## Best selling products", ""])
    for product in metrics["top_products"]:
        lines.append(f"- {product['product_name']}: {product['quantity']} units")
    lines.extend(["", "## Alerts", ""])
    lines.extend(f"- {alert['message']}" for alert in report["alerts"])
    if not report["alerts"]:
        lines.append("No configured threshold exceeded.")
    lines.extend(["", f"## Analysis ({report['analysis']['mode']})", "", report["analysis"]["summary"], ""])
    lines.extend(f"- {action}" for action in report["analysis"]["actions"])
    lines.extend(["", "## Evidence and limitations", ""])
    lines.extend(f"- {value}" for value in report["analysis"]["limitations"])
    lines.extend(["", "Sources: " + ", ".join(report["analysis"]["source_ids"]), "",
                  f"Report ID: {report['id']}"])
    return "\n".join(lines) + "\n"


def html_report(report, *, banner="DAILY BUSINESS REVIEW", generated_at=None):
    metrics = report["metrics"]
    cards = [("Revenue", f"{metrics['currency']} {metrics['revenue']}"),
             ("Completed orders", str(metrics["completed_orders"])),
             ("Repeat customers", str(metrics["repeat_customers"])),
             ("Cancellation rate", f"{metrics['cancellation_rate_percent']:.2f}%")]
    cards_html = "".join(f"<section><span>{escape(label)}</span><strong>{escape(value)}</strong></section>" for label, value in cards)
    body = []
    list_open = False
    for line in markdown_report(report).splitlines()[2:]:
        if line.startswith("- "):
            if not list_open:
                body.append("<ul>")
                list_open = True
            body.append(f"<li>{escape(line[2:])}</li>")
            continue
        if list_open:
            body.append("</ul>")
            list_open = False
        if line.startswith("## "):
            body.append(f"<h2>{escape(line[3:])}</h2>")
        elif line:
            body.append(f"<p>{escape(line)}</p>")
    if list_open:
        body.append("</ul>")
    report_heading = f"{report['date']} · {report['timezone']}"
    if generated_at is not None:
        report_heading += f" · Generated {generated_at:%d %b %Y at %H:%M:%S %Z}"
    return """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>AaplaSwad daily report</title><style>
body{margin:0;background:#f5f3ee;color:#243d35;font:16px/1.6 system-ui,sans-serif}main{max-width:1000px;margin:auto;padding:48px 24px}
header{border-bottom:2px solid #d7dfd2;margin-bottom:28px}h1{font-size:38px;line-height:1.2}header p{color:#536d60}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:16px}section{padding:20px;background:#fff;border-radius:12px}
span{display:block;font-size:13px;color:#536d60}strong{font-size:26px}article{overflow-wrap:anywhere;background:#fff;padding:26px;border-radius:12px;margin-top:24px}h2{font-size:20px;margin-top:28px}li{margin:8px 0}
@media print{body{background:white}main{padding:0}article{padding:0}} </style><main><header><p>""" + escape(banner) + "</p><h1>AaplaSwad</h1><p>" + escape(report_heading) + "</p></header><div class=cards>" + cards_html + "</div><article>" + "".join(body) + "</article></main></html>"


def write_html_file(path, contents):
    with NamedTemporaryFile(dir=path.parent, suffix=".tmp", mode="w", encoding="utf-8", delete=False) as destination:
        temporary = Path(destination.name)
        try:
            destination.write(contents)
            destination.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def export_html_report(report, export_directory, *, dummy_orders=False):
    generated_at = datetime.now(ZoneInfo(report["timezone"]))
    directory = Path(export_directory)
    directory.mkdir(parents=True, exist_ok=True)
    filename = f"review-{report['date']}-{generated_at:%Y%m%d-%H%M%S-%f}-{uuid4().hex[:8]}.html"
    banner = "NIGHTLY DEMO · SYNTHETIC ORDERS" if dummy_orders else "DAILY BUSINESS REVIEW"
    contents = html_report(report, banner=banner, generated_at=generated_at)
    write_html_file(directory / filename, contents)
    write_html_file(directory / "latest.html", contents)
    return {"filename": filename, "latest_filename": "latest.html", "generated_at": generated_at.isoformat()}
