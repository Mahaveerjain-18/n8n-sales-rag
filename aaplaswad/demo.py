from datetime import date, timedelta


def sample_data(day="2026-12-02"):
    target = date.fromisoformat(day)
    rows = []

    def add(suffix, offset, customer, status, product, quantity, price):
        rows.append({"order_id": f"demo-{day}-{suffix}", "customer_id": customer,
                     "order_date": (target - timedelta(days=offset)).isoformat(), "status": status,
                     "items": [{"item_id": "1", "product_id": product.lower().replace(" ", "-"),
                                "product_name": product, "quantity": quantity, "unit_price": price}]})

    add("old", 12, "C001", "completed", "Vada Pav", 2, "30.00")
    add("week", 7, "C002", "completed", "Misal Pav", 6, "100.00")
    for index in range(4):
        add(f"yesterday-{index}", 1, f"C{index + 10:03}", "completed", "Lunch Thali", 1, "175.00")
    add("today-1", 0, "C001", "completed", "Vada Pav", 4, "30.00")
    add("today-2", 0, "C099", "completed", "Misal Pav", 2, "100.00")
    add("today-3", 0, "C003", "cancelled", "Lunch Thali", 1, "175.00")
    add("today-4", 0, "C004", "pending", "Vada Pav", 1, "30.00")
    return {"orders": rows, "covered_dates": [day]}


def nightly_sample_data(day):
    target = date.fromisoformat(day)
    days = [target - timedelta(days=offset) for offset in range(27, -1, -1)]
    products = [("vada-pav", "Vada Pav", "30.00"), ("misal-pav", "Misal Pav", "100.00"),
                ("lunch-thali", "Lunch Thali", "175.00"), ("chai", "Chai", "20.00")]
    orders = []
    for business_day in days:
        stamp = business_day.isoformat()
        day_number = business_day.toordinal()
        order_count = 4 + (day_number * 7) % 8
        for order_index in range(order_count):
            status_marker = (day_number + 3 * order_index) % 13
            if status_marker < 2:
                status = "cancelled"
            elif status_marker == 2:
                status = "pending"
            else:
                status = "completed"
            customer_id = f"dummy-regular-{(day_number + order_index) % 11}"
            if order_index % 4 == 0:
                customer_id = f"dummy-first-{stamp}-{order_index}"
            items = []
            for item_index in range(1 + int(order_index % 3 == 0)):
                product = products[(day_number + order_index + item_index) % len(products)]
                items.append({"item_id": str(item_index + 1), "product_id": product[0], "product_name": product[1],
                              "quantity": 1 + (day_number + order_index + item_index) % 3, "unit_price": product[2]})
            orders.append({"order_id": f"dummy-{stamp}-{order_index}", "customer_id": customer_id,
                           "order_date": stamp, "status": status, "items": items})
    return {"orders": orders, "covered_dates": [business_day.isoformat() for business_day in days]}
