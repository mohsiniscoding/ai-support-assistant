"""Write a large, realistic guidelines file for testing retrieval.

uv run python manage.py make_large_guidelines --size-mb 10
"""

import random
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

PRODUCTS = [
    "VPN desktop app",
    "VPN mobile app",
    "browser extension",
    "router setup",
    "family plan",
    "business plan",
    "dedicated IP",
    "kill switch",
    "split tunnelling",
    "WireGuard protocol",
    "OpenVPN protocol",
    "account portal",
    "e-book store",
    "paperback orders",
    "gift cards",
    "loyalty points",
    "pre-orders",
    "audiobooks",
    "student discount",
    "international shipping",
]
ISSUES = [
    "Connection Failures",
    "Slow Performance",
    "Billing Errors",
    "Refund Requests",
    "Login Problems",
    "Installation Errors",
    "Delayed Delivery",
    "Damaged Items",
    "Wrong Item Sent",
    "Subscription Changes",
    "Cancellation Requests",
    "Device Limit Reached",
    "Payment Declined",
    "Missing Order",
    "Data Privacy Questions",
]
STEPS = [
    "Acknowledge the problem and apologise for the inconvenience.",
    "Verify the customer's account and confirm their plan.",
    "Ask for any error code shown, for example {code}.",
    "Check the order or subscription status in the admin system.",
    "Suggest switching server location or protocol and reconnecting.",
    "Request a screenshot or photo if the problem is visual.",
    "Offer a replacement, refund or account credit according to policy.",
    "Escalate to the {team} team if the issue persists after two attempts.",
    "Confirm the new delivery date or resolution time with the customer.",
    "Explain how to update payment details in the account portal.",
    "Check the status page for known outages before troubleshooting.",
    "Walk the customer through a clean uninstall and reinstall.",
    "Never share another customer's details or internal notes.",
    "Record the case number and summary in the support log.",
]
TEAMS = ["billing", "engineering", "security", "logistics", "finance"]
REPLIES = [
    "Hello [Name], I'm sorry about the trouble with your {product}. {step} Please let me know if this helps.",
    "Hello [Name], thank you for contacting us about {issue_lower}. I have checked your account and {step_lower}",
    "Hello [Name], I understand how frustrating this is. Could you share the error code ({code}) you see? Meanwhile, {step_lower}",
]


def section(number, rng):
    product, issue = rng.choice(PRODUCTS), rng.choice(ISSUES)
    code = f"E-{rng.randint(1000, 9999)}"

    def fill(text):
        return text.format(code=code, team=rng.choice(TEAMS))

    steps = [fill(step) for step in rng.sample(STEPS, rng.randint(4, 7))]
    reply = rng.choice(REPLIES).format(
        product=product,
        issue_lower=issue.lower(),
        code=code,
        step=steps[1],
        step_lower=steps[1][0].lower() + steps[1][1:],
    )
    lines = [f"{number}. {issue}: {product.title()}", "Approach to solve:"]
    lines += [f"- {step}" for step in steps]
    lines += ["", "Sample reply:", reply, ""]
    return "\n".join(lines) + "\n"


def generate_sections(size_bytes: int, seed: int = 42):
    """Numbered sections, in order, until the next one would pass size_bytes."""
    rng = random.Random(seed)
    written, number = 0, 0
    while True:
        text = section(number + 1, rng)
        size = len(text.encode())
        if written + size > size_bytes:
            return
        yield text
        written += size
        number += 1


class Command(BaseCommand):
    help = "Write a realistic guidelines file of about the given size."

    def add_arguments(self, parser):
        parser.add_argument("--size-mb", type=float, default=10)
        parser.add_argument(
            "--output",
            default=str(
                settings.BASE_DIR.parent
                / "example_guidelines"
                / "generated"
                / "large_guidelines.txt"
            ),
        )
        parser.add_argument("--seed", type=int, default=42)

    def handle(self, *args, size_mb, output, seed, **options):
        path = Path(output)
        path.parent.mkdir(parents=True, exist_ok=True)
        sections = list(generate_sections(int(size_mb * 1024 * 1024), seed))
        path.write_text("".join(sections), encoding="utf-8")
        size = path.stat().st_size / 1024 / 1024
        self.stdout.write(f"Wrote {len(sections):,} sections, {size:.2f} MB, to {path}")
