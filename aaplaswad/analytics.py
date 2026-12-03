from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP


def amount(minor):
    return f"{Decimal(minor) / 100:.2f}"


def percentage(numerator, denominator):
    if denominator == 0:
        return None
    return float((Decimal(numerator) * 100 / Decimal(denominator)).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP))


def metrics(orders, day, currency):
    daily = [order for order in orders if order["date"] == day]
    completed = [order for order in daily if order["status"] == "completed"]
    past_customers = {order["customer_id"] for order in orders
                      if order["date"] < day and order["status"] == "completed"}
    customers = {order["customer_id"] for order in completed}
    products = defaultdict(lambda: {"quantity": 0, "revenue_minor": 0})
    revenue = 0
    for order in completed:
        for item in order["items"]:
            value = item["quantity"] * item["unit_price_minor"]
            revenue += value
            product = products[item["product_id"]]
            product.update(product_id=item["product_id"], product_name=item["product_name"])
            product["quantity"] += item["quantity"]
            product["revenue_minor"] += value
    ranking = sorted(products.values(), key=lambda product: (-product["quantity"], -product["revenue_minor"], product["product_id"]))
    cancelled = sum(order["status"] == "cancelled" for order in daily)
    return {
        "date": day, "currency": currency, "total_orders": len(daily),
        "completed_orders": len(completed), "cancelled_orders": cancelled,
        "pending_orders": sum(order["status"] == "pending" for order in daily),
        "revenue_minor": revenue, "revenue": amount(revenue),
        "average_order_value": amount(int((Decimal(revenue) / len(completed)).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP))) if completed else "0.00",
        "cancellation_rate_percent": percentage(cancelled, len(daily)) or 0.0,
        "unique_customers": len(customers), "new_customers": len(customers - past_customers),
        "repeat_customers": len(customers & past_customers), "top_products": ranking[:5],
    }


def comparisons(orders, day, coverage, currency):
    current = metrics(orders, day, currency)
    result = {}
    for label, offset in (("previous_day", 1), ("previous_week", 7)):
        previous_day = (date.fromisoformat(day) - timedelta(days=offset)).isoformat()
        if previous_day not in coverage:
            result[label] = {"date": previous_day, "available": False,
                             "revenue_change_percent": None, "reason": "No confirmed source coverage"}
            continue
        previous = metrics(orders, previous_day, currency)
        result[label] = {
            "date": previous_day, "available": True, "metrics": previous,
            "revenue_change_percent": percentage(current["revenue_minor"] - previous["revenue_minor"],
                                                  previous["revenue_minor"]),
            "cancellation_rate_change_points": round(current["cancellation_rate_percent"] - previous["cancellation_rate_percent"], 2),
        }
    return result


def alerts_for(current, compared, settings):
    alerts = []
    for label, comparison in compared.items():
        change = comparison.get("revenue_change_percent")
        if change is not None and change <= -settings.sales_drop_percent:
            alerts.append({"code": "sales_drop", "basis": label,
                           "message": f"Revenue fell {abs(change):.2f}% versus {comparison['date']}.",
                           "evidence": [current["date"], comparison["date"]]})
    if current["total_orders"] and current["cancellation_rate_percent"] >= settings.cancellation_rate_percent:
        alerts.append({"code": "high_cancellations", "basis": "today",
                       "message": f"Cancellation rate is {current['cancellation_rate_percent']:.2f}%.",
                       "evidence": [current["date"]]})
    previous = compared["previous_day"]
    if previous.get("available") and previous["cancellation_rate_change_points"] >= settings.cancellation_increase_points:
        alerts.append({"code": "cancellation_increase", "basis": "previous_day",
                       "message": f"Cancellation rate rose {previous['cancellation_rate_change_points']:.2f} percentage points.",
                       "evidence": [current["date"], previous["date"]]})
    return alerts


def retrieve_history(orders, coverage, day, currency, limit=14):
    target = date.fromisoformat(day)
    cutoff = (target - timedelta(days=90)).isoformat()
    candidates = sorted((value for value in coverage if cutoff <= value < day), reverse=True)
    priority = [(target - timedelta(days=offset)).isoformat() for offset in (1, 7)]
    priority += [value for value in candidates if date.fromisoformat(value).weekday() == target.weekday()]
    priority += candidates
    selected = list(dict.fromkeys(value for value in priority if value in candidates))[:limit]
    return [{"source_id": f"daily:{value}", "metrics": metrics(orders, value, currency)} for value in selected]
