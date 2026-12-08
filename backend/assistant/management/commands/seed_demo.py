"""Create the demo agents, their companies and sample chats.

uv run python manage.py seed_demo                 # no AI calls, free, under a second
uv run python manage.py seed_demo --demo-account  # also the `demo` agent with lots of data (~4 s)
uv run python manage.py seed_demo --record        # rebuild the stored data first (a few cents)
"""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from assistant.seed import demo


class Command(BaseCommand):
    help = "Create demo agents with companies and chats (local development only)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--record",
            action="store_true",
            help="Re-embed the samples and re-run the chats through the AI first.",
        )
        parser.add_argument(
            "--demo-account",
            action="store_true",
            help="Also create the `demo` agent: 20 companies, 800 chats, 40,000 replies.",
        )

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("seed_demo is for local development (DEBUG=True) only.")
        try:
            if options["record"]:
                demo.record(log=self.stdout.write)
            data = demo.load_data()
            counts = demo.seed(data)
            bulk = demo.seed_bulk(data) if options["demo_account"] else None
        except demo.DemoDataError as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded {counts['agents']} agents, {counts['companies']} companies "
                f"and {counts['chats']} chats."
            )
        )
        logins = [a["username"] for a in demo.AGENTS]
        if bulk:
            self.stdout.write(
                self.style.SUCCESS(
                    f"Seeded demo with {bulk['companies']} companies, "
                    f"{bulk['chats']} chats and {bulk['exchanges']:,} replies."
                )
            )
            logins.append(demo.BULK_AGENT["username"])
        self.stdout.write(
            f"Log in as {', '.join(logins)} with password {demo.PASSWORD}"
        )
