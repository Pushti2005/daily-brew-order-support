"""Generate realistic orders.csv (~1,000 rows) and tickets.csv for Daily Brew support."""

from __future__ import annotations

import csv
import random
from datetime import datetime, timedelta
from pathlib import Path

SEED_ORDERS = [
    {
        "order_id": "DB10231",
        "customer_phone": "9876500011",
        "customer_name": "Asha R",
        "created_at": "2026-11-20T10:12:00",
        "status": "shipped",
        "courier": "Delhivery",
        "awb": "DL883201",
        "pincode": "560034",
        "items": "Cold Brew 6-pack x1",
        "total": "540",
    },
    {
        "order_id": "DB10232",
        "customer_phone": "9876500022",
        "customer_name": "Rohit K",
        "created_at": "2026-11-21T14:40:00",
        "status": "delivered",
        "courier": "BlueDart",
        "awb": "BD772110",
        "pincode": "400050",
        "items": "Beans 250g x2",
        "total": "798",
    },
    {
        "order_id": "DB10233",
        "customer_phone": "9876500011",
        "customer_name": "Asha R",
        "created_at": "2026-11-25T09:05:00",
        "status": "packed",
        "courier": "",
        "awb": "",
        "pincode": "560034",
        "items": "Instant Coffee x3",
        "total": "747",
    },
    {
        "order_id": "DB10234",
        "customer_phone": "9876500033",
        "customer_name": "Meera S",
        "created_at": "2026-11-18T18:22:00",
        "status": "returned",
        "courier": "Delhivery",
        "awb": "DL883355",
        "pincode": "110017",
        "items": "Cold Brew 6-pack x1",
        "total": "540",
    },
]

SEED_TICKETS = [
    {
        "ticket_id": "T501",
        "customer_phone": "9876500011",
        "created_at": "2026-11-26T11:00:00",
        "channel": "whatsapp",
        "message": "where is my order??",
        "status": "open",
    },
    {
        "ticket_id": "T502",
        "customer_phone": "9876500033",
        "created_at": "2026-11-26T12:30:00",
        "channel": "email",
        "message": "I never got my coffee, refund please",
        "status": "open",
    },
]

ORDER_FIELDNAMES = [
    "order_id",
    "customer_phone",
    "customer_name",
    "created_at",
    "status",
    "courier",
    "awb",
    "pincode",
    "items",
    "total",
]

TICKET_FIELDNAMES = [
    "ticket_id",
    "customer_phone",
    "created_at",
    "channel",
    "message",
    "status",
]

FIRST_NAMES = [
    "Aarav", "Aditi", "Ananya", "Arjun", "Bhavna", "Chirag", "Deepak", "Divya",
    "Esha", "Farhan", "Gaurav", "Harini", "Ishaan", "Jaya", "Karan", "Kavya",
    "Lakshmi", "Manish", "Neha", "Nikhil", "Pooja", "Pranav", "Priya", "Rahul",
    "Riya", "Rohan", "Sanya", "Siddharth", "Sneha", "Tanvi", "Varun", "Vikram",
]
LAST_INITIALS = list("ABCDEFGHJKLMNPRSTV")
PINCODES = ["560034", "560001", "400050", "400001", "110017", "110001", "500081", "600001", "411001", "700001", "302001"]
COURIERS = [("Delhivery", "DL"), ("BlueDart", "BD"), ("Xpressbees", "XB"), ("DTDC", "DT")]
PRODUCTS = [
    ("Cold Brew 6-pack", 540),
    ("Beans 250g", 399),
    ("Instant Coffee", 249),
    ("Hazelnut Roast 250g", 429),
    ("Filter Coffee 500g", 480),
    ("Pour Over Sachets 10-pack", 350),
]
CHANNELS = ["whatsapp", "email", "instagram", "chat"]
TICKET_MESSAGES = [
    "where is my order??",
    "Tracking hasn't updated in days, please check",
    "Order still shows packed, when will it ship?",
    "Says delivered on app but I didn't receive it",
    "I never got my coffee, refund please",
    "Can you share the AWB tracking link for my latest order?",
    "Delivery delayed for over a week now!",
    "Package returned without attempt, please reship",
]


def generate_datasets(
    output_dir: Path,
    total_orders: int = 1000,
    total_tickets: int = 60,
    seed: int = 42,
    reference_time: datetime | None = None,
) -> tuple[Path, Path]:
    """Generate orders.csv and tickets.csv in output_dir and return their paths."""
    rng = random.Random(seed)
    ref_dt = reference_time or datetime(2026, 12, 14, 18, 0, 0)
    output_dir.mkdir(parents=True, exist_ok=True)

    # Build customer pool (350 customers so repeat orders are common)
    customers: list[tuple[str, str, str]] = [
        ("9876500011", "Asha R", "560034"),
        ("9876500022", "Rohit K", "400050"),
        ("9876500033", "Meera S", "110017"),
    ]
    used_phones = {c[0] for c in customers}
    while len(customers) < 350:
        phone = f"9{rng.randint(100000000, 999999999)}"
        if phone in used_phones:
            continue
        used_phones.add(phone)
        name = f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_INITIALS)}"
        customers.append((phone, name, rng.choice(PINCODES)))

    orders = list(SEED_ORDERS)
    used_awbs = {o["awb"] for o in orders if o["awb"]}

    statuses = ["delivered", "shipped", "packed", "returned"]
    status_weights = [0.55, 0.24, 0.14, 0.07]

    for idx in range(len(SEED_ORDERS), total_orders):
        order_id = f"DB{10231 + idx}"
        phone, name, pincode = rng.choice(customers)
        status = rng.choices(statuses, weights=status_weights, k=1)[0]

        # Spread created_at over the past 40 days; bias packed toward recent days
        if status == "packed":
            days_ago = rng.randint(0, 4)
        elif status == "shipped":
            days_ago = rng.randint(1, 18)
        else:
            days_ago = rng.randint(2, 40)

        created_dt = ref_dt - timedelta(
            days=days_ago,
            hours=rng.randint(0, 23),
            minutes=rng.randint(0, 59),
            seconds=rng.randint(0, 59),
        )

        if status == "packed":
            courier = ""
            awb = ""
        else:
            courier, prefix = rng.choice(COURIERS)
            while True:
                awb = f"{prefix}{rng.randint(100000, 999999)}"
                if awb not in used_awbs:
                    used_awbs.add(awb)
                    break

        product_name, unit_price = rng.choice(PRODUCTS)
        qty = rng.randint(1, 3)
        items = f"{product_name} x{qty}"
        total = unit_price * qty

        orders.append(
            {
                "order_id": order_id,
                "customer_phone": phone,
                "customer_name": name,
                "created_at": created_dt.strftime("%Y-%m-%dT%H:%M:%S"),
                "status": status,
                "courier": courier,
                "awb": awb,
                "pincode": pincode,
                "items": items,
                "total": str(total),
            }
        )

    # Generate tickets referencing real customers
    tickets = list(SEED_TICKETS)
    customer_phones = [c[0] for c in customers]
    # Guarantee repeat open tickets for Asha R and a few other customers
    repeat_phones = ["9876500011"] + rng.sample(customer_phones[3:], k=6)

    for idx in range(len(SEED_TICKETS), total_tickets):
        ticket_id = f"T{501 + idx}"
        if idx < len(SEED_TICKETS) + len(repeat_phones):
            phone = repeat_phones[idx - len(SEED_TICKETS)]
            t_status = "open"
        else:
            phone = rng.choice(customer_phones)
            t_status = "open" if rng.random() < 0.72 else "closed"

        created_dt = ref_dt - timedelta(
            days=rng.randint(0, 10),
            hours=rng.randint(0, 23),
            minutes=rng.randint(0, 59),
        )
        tickets.append(
            {
                "ticket_id": ticket_id,
                "customer_phone": phone,
                "created_at": created_dt.strftime("%Y-%m-%dT%H:%M:%S"),
                "channel": rng.choice(CHANNELS),
                "message": rng.choice(TICKET_MESSAGES),
                "status": t_status,
            }
        )

    orders_path = output_dir / "orders.csv"
    with orders_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=ORDER_FIELDNAMES)
        writer.writeheader()
        writer.writerows(orders)

    tickets_path = output_dir / "tickets.csv"
    with tickets_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=TICKET_FIELDNAMES)
        writer.writeheader()
        writer.writerows(tickets)

    return orders_path, tickets_path


if __name__ == "__main__":
    data_dir = Path(__file__).resolve().parent.parent / "data"
    o_path, t_path = generate_datasets(data_dir)
    print(f"Generated {o_path} and {t_path}")
