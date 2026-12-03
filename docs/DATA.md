# Order data contract

## JSON

```json
{
  "orders": [
    {
      "order_id": "O-1001",
      "customer_id": "C-001",
      "order_date": "2026-12-02T14:30:00+05:30",
      "status": "completed",
      "currency": "INR",
      "items": [
        {"item_id": "1", "product_id": "vada-pav", "product_name": "Vada Pav", "quantity": 4, "unit_price": "30.00"}
      ]
    }
  ],
  "covered_dates": ["2026-12-02"]
}
```

All fields in the example order and items are required except currency, which defaults to the configured currency. `covered_dates` is optional for nonempty dates, since each represented day is marked covered. It is necessary to confirm a date with no orders. Only assert complete days. Do not submit partial extracts as complete daily snapshots.

## CSV and Google Sheets

Use one item per row with these exact headers:

```text
order_id,customer_id,order_date,status,item_id,product_id,product_name,quantity,unit_price,currency
```

Currency is optional. All rows for a particular order must have the same order header. Distinct lines need distinct `item_id` values even if they sell the same product. Exact repeated item rows are collapsed. Conflicting copies of an item reject the batch. Extra Google Sheets metadata columns are ignored. HTTP input can provide `{"rows": [...]}` instead of nested `orders`, but never both.

The Sheets workflow reads all rows, so include historical purchases if repeat-customer metrics are required. A successful full-sheet read marks the previous day as covered, including a zero-order day in an otherwise nonempty sheet. A completely empty sheet stops for review; explicitly import an empty covered date after confirming it is correct.

## Validation and corrections

- Valid statuses: `completed`, `cancelled`, `pending`; `canceled` is normalized to `cancelled`. Other statuses fail until mapped at the source.
- Quantity is a positive whole number. Prices must be finite, nonnegative, at most 100,000,000 per unit and have no more than two decimal places. Booleans are not numbers for this purpose.
- IDs and names are 1–200 characters without control characters.
- Date-only input is a local business date. Timestamps must include an offset and are converted into the configured business timezone. Naive timestamps are rejected.
- A mixed-currency batch is rejected. There is no exchange-rate conversion.
- A database is bound to its configured currency and business timezone. Changing either requires a new database and reimport, preventing silent relabeling of money or dates.
- Exact duplicate order IDs are collapsed within a batch. Conflicting duplicates within a batch reject everything before any database mutation.
- Reimporting an existing order updates its complete record. This supports pending-to-completed and completed-to-cancelled corrections. A corrected report gets a new immutable report ID when its aggregate evidence changes.
- Import uses upserts, not replace-all semantics. Removing a row from a source sheet does not remove its stored order; keep historical orders and correct their status instead. Explicit deletion/refund support is not implemented.
- Coverage is a caller assertion, not proof of upstream freshness. The source must be complete and reconciled before the nightly job runs. Do not mark coverage on failed extraction.

## Metric definitions

| Metric | Definition |
| --- | --- |
| Total orders | All validated unique orders on the business date |
| Revenue | Sum of `quantity × unit_price` for completed orders; integer minor units internally |
| Average order value | Revenue / completed orders, rounded half-up to two decimals; zero if none |
| Best selling products | Completed units descending, then revenue descending, then product ID |
| Cancellation rate | Cancelled / all orders, including pending orders, multiplied by 100 |
| New customers | Unique completed-order customers with no earlier completed order in imported history |
| Repeat customers | Unique completed-order customers with an earlier completed order in imported history |
| Daily comparison | Previous calendar business date |
| Weekly comparison | Same weekday seven days earlier, not a seven-day total |
| Revenue change | `(current - baseline) / baseline × 100`; null for zero or missing baseline |
| Cancellation increase | Percentage-point difference, not relative percent growth |

Pending and cancelled orders do not contribute revenue, product units or customer counts. Incomplete history can overstate new customers; every report includes that limitation. Refunds, tax, discounts, delivery fees, profit and inventory are not separately modeled. Map actual net item prices before import if that is the desired revenue definition.
