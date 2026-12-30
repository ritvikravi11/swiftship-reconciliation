"""Create a repeatable month of sample ERP, tracking, and billing data."""

import csv
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"


def main():
    orders, events, invoices = [], [], []
    carriers = ("BlueLine", "NorthStar", "ParcelJet")
    for number in range(1, 61):
        order_id = f"ORD-{number:03}"
        carrier = carriers[(number - 1) % len(carriers)]
        tier = "Enterprise" if number % 2 else "Standard"
        promised = datetime(2026, 12, 10 if number == 17 else 2 + number % 25,
                            17, tzinfo=timezone.utc)
        status = {8: "Cancelled", 9: "Duplicate"}.get(number, "Active")
        orders.append({
            "order_id": order_id,
            "carrier": "" if number == 22 else carrier,
            "tier": tier,
            "promised_at": promised.isoformat() if number % 2 else promised.strftime("%d/%m/%Y %H:%M"),
            "status": status,
            "order_value_usd": 450 + 5 * number,
            "contracted_usd": 100,
            "sla_penalty_usd": 25 if tier == "Enterprise" else 12,
        })
        if number != 9:
            stages = [
                ("PickedUp", promised - timedelta(days=2)),
                ("InTransit", promised - timedelta(days=1)),
            ]
            if number not in {12, 13, 14}:
                delay = timedelta(hours=18 if number in {17, 31, 42} else -2)
                stages.append(("Delivered", promised + delay))
            if number == 24:
                stages.append(("InTransit", promised + timedelta(hours=1)))
            for sequence, (tracking_status, timestamp) in enumerate(stages, start=1):
                events.append({
                    "event_id": f"EV-{number:03}-{sequence}",
                    "order_id": order_id,
                    "carrier": carrier,
                    "status": tracking_status,
                    "event_at": timestamp.isoformat(),
                })
        invoices.append({
            "invoice_id": f"INV-{number:03}",
            "order_id": order_id,
            "carrier": carrier,
            "invoiced_at": (promised + timedelta(days=1)).isoformat(),
            "currency": "EUR" if number == 27 else "USD",
            "amount": {17: "$130.00", 27: "€ 110,00", 35: 142, 48: "100.75"}.get(number, 100),
        })

    orders.extend([orders[4].copy(), {**orders[40], "order_id": "ORD-BAD", "promised_at": "31/02/2026 12:00"}])
    events.reverse()
    events.extend([
        events[0].copy(),
        {**events[0], "event_id": "EV-ORPHAN", "order_id": "ORD-999"},
        {**events[0], "event_id": "EV-BAD", "status": "Flying"},
    ])
    invoices.extend([
        invoices[16].copy(),
        {**invoices[4], "invoice_id": "INV-005-EXTRA", "invoiced_at": "2026-12-25T10:00:00+00:00"},
        {**invoices[0], "invoice_id": "INV-ORPHAN", "order_id": "ORD-998"},
        {**invoices[0], "invoice_id": "INV-BAD", "currency": "XXX"},
    ])

    DATA.mkdir(exist_ok=True)
    with (DATA / "orders.csv").open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=list(orders[0]))
        writer.writeheader()
        writer.writerows(orders)
    for filename, records in (("tracking_events.json", events), ("invoices.json", invoices)):
        (DATA / filename).write_text(json.dumps(records, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {len(orders)} ERP rows, {len(events)} events, and {len(invoices)} invoices.")


if __name__ == "__main__":
    main()
