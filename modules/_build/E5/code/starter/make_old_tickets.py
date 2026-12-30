"""Writes old_tickets.jsonl: 1,000 invented tickets from the last months. python make_old_tickets.py"""
import json
import random
from pathlib import Path

TEXTS = ["Order {o} was charged twice. Please refund one payment.", "Order {o} never arrived. Where is it?",
         "I forgot my password for the shop.", "The app closes when I open order {o}.", "The invoice for {o} shows the wrong name.",
         "Do you deliver to {c}?", "Thank you, {c} got the parcel in two days.", "Someone changed my email address and I did not do it.",
         "The charger from order {o} got so hot that it burned the table.", "Please call me on +91 98765 43{n:03} about {o}.",
         "ऑर्डर {o} का पैसा दो बार कटा है।", "Refund {o} kab tak aayega? Mail: user{n}@example.com"]
CITIES = ["Pune", "Kolkata", "Delhi", "Chennai", "Mumbai"]


def main() -> None:
    chance = random.Random(5)
    lines = [{"id": f"t{i:04}", "text": chance.choice(TEXTS).format(o=f"ord_{chance.randint(1, 120):04}", n=i % 1000,
                                                                    c=chance.choice(CITIES))} for i in range(1, 1001)]
    Path("old_tickets.jsonl").write_text("".join(json.dumps(line, ensure_ascii=False) + "\n" for line in lines), encoding="utf-8")
    print(f"old_tickets.jsonl: {len(lines)} tickets")


if __name__ == "__main__":
    main()
