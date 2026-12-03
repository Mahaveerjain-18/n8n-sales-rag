import json
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo


class ValidationError(ValueError):
    pass


def text(value, field):
    if not isinstance(value, (str, int)) or isinstance(value, bool):
        raise ValidationError(f"{field} must be text")
    value = str(value).strip()
    if not value or len(value) > 200 or any(ord(char) < 32 for char in value):
        raise ValidationError(f"{field} must contain 1–200 characters without control characters")
    return value


def business_date(value, timezone):
    if not isinstance(value, str):
        raise ValidationError("order_date must be an ISO date or timezone-aware timestamp")
    try:
        if len(value) == 10:
            return date.fromisoformat(value).isoformat()
        timestamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if timestamp.tzinfo is None:
            raise ValueError("missing timezone")
        return timestamp.astimezone(ZoneInfo(timezone)).date().isoformat()
    except ValueError as error:
        raise ValidationError("order_date must be YYYY-MM-DD or an ISO timestamp with timezone") from error


def money(value):
    try:
        amount = Decimal(str(value))
        if not amount.is_finite() or amount < 0 or amount > 100_000_000:
            raise ValueError()
        minor = amount * 100
        if minor != minor.to_integral_value():
            raise ValueError()
        return int(minor)
    except (InvalidOperation, ValueError, TypeError) as error:
        raise ValidationError("unit_price must be nonnegative with at most two decimals") from error


def normalize_order(order, settings):
    if not isinstance(order, dict):
        raise ValidationError("Each order must be an object")
    required = ("order_id", "customer_id", "order_date", "status", "items")
    if any(field not in order for field in required):
        raise ValidationError("Order requires order_id, customer_id, order_date, status and items")
    status = str(order["status"]).strip().lower()
    if status == "canceled":
        status = "cancelled"
    if status not in {"completed", "cancelled", "pending"}:
        raise ValidationError("status must be completed, cancelled or pending")
    if order.get("currency", settings.currency) != settings.currency:
        raise ValidationError("Mixed currencies are not supported")
    if not isinstance(order["items"], list) or not order["items"]:
        raise ValidationError("Every order requires at least one item")
    items = {}
    for item in order["items"]:
        if not isinstance(item, dict) or any(field not in item for field in (
                "item_id", "product_id", "product_name", "quantity", "unit_price")):
            raise ValidationError("Items require item_id, product_id, product_name, quantity and unit_price")
        try:
            quantity = Decimal(str(item["quantity"]))
            if not quantity.is_finite() or not 1 <= quantity <= 1_000_000 or quantity != int(quantity):
                raise ValueError()
        except (InvalidOperation, ValueError, TypeError) as error:
            raise ValidationError("quantity must be a positive whole number") from error
        normalized = {
            "item_id": text(item["item_id"], "item_id"),
            "product_id": text(item["product_id"], "product_id"),
            "product_name": text(item["product_name"], "product_name"),
            "quantity": int(quantity), "unit_price_minor": money(item["unit_price"]),
        }
        previous = items.get(normalized["item_id"])
        if previous and previous != normalized:
            raise ValidationError("Conflicting duplicate item_id within an order")
        items[normalized["item_id"]] = normalized
    return {
        "order_id": text(order["order_id"], "order_id"),
        "customer_id": text(order["customer_id"], "customer_id"),
        "date": business_date(order["order_date"], settings.timezone),
        "status": status, "currency": settings.currency,
        "items": sorted(items.values(), key=lambda item: item["item_id"]),
    }


def normalize_orders(orders, settings):
    if not isinstance(orders, list) or len(orders) > 100_000:
        raise ValidationError("orders must be a list of at most 100000 records")
    unique = {}
    duplicates = 0
    for index, order in enumerate(orders, 1):
        try:
            normalized = normalize_order(order, settings)
        except ValidationError as error:
            raise ValidationError(f"Order {index}: {error}") from error
        previous = unique.get(normalized["order_id"])
        if previous:
            if previous != normalized:
                raise ValidationError(f"Order {index}: conflicting duplicate order_id")
            duplicates += 1
        unique[normalized["order_id"]] = normalized
    return list(unique.values()), duplicates


def rows_to_orders(rows):
    if not isinstance(rows, list):
        raise ValidationError("rows must be a list")
    orders = {}
    for index, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            raise ValidationError(f"Row {index} must be an object")
        try:
            order_id = text(row["order_id"], "order_id")
            header = {field: row[field] for field in ("order_id", "customer_id", "order_date", "status")}
            if row.get("currency"):
                header["currency"] = row["currency"]
            item = {field: row[field] for field in (
                "item_id", "product_id", "product_name", "quantity", "unit_price")}
        except KeyError as error:
            raise ValidationError(f"Row {index}: missing column {error.args[0]}") from error
        if order_id in orders:
            if {key: value for key, value in orders[order_id].items() if key != "items"} != header:
                raise ValidationError(f"Row {index}: inconsistent order header")
            orders[order_id]["items"].append(item)
        else:
            orders[order_id] = {**header, "items": [item]}
    return list(orders.values())


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
