"""Demo agents, companies and chats for `manage.py seed_demo`.

Everything the seed needs is stored in demo_data.json: the guideline chunks
with their embeddings, and chats recorded from the real reply pipeline. So
seeding makes no AI calls and costs nothing. `seed_demo --record` rebuilds
that file (a few cents) when the prompt or embedding model changes.
"""

import json
from contextlib import contextmanager
from datetime import timedelta
from itertools import cycle, islice
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from assistant.models import Conversation, Exchange
from assistant.services import start_exchange
from companies.models import Company
from companies.services import save_guideline
from retrieval.indexing import index_text
from retrieval.models import GuidelineChunk

DATA_FILE = Path(__file__).with_name("demo_data.json")
EXAMPLES = settings.BASE_DIR.parent / "example_guidelines"
PASSWORD = "password!1"  # local demo only; documented in the README

AGENTS = [
    {"username": "emma", "first_name": "Emma", "last_name": "Clarke"},
    {"username": "james", "first_name": "James", "last_name": "Turner"},
]
COMPANIES = {
    "Inkwell Books": ("Online bookstore", "inkwell_books_guidelines.txt"),
    "Cascade VPN": ("Consumer VPN service", "cascade_vpn_guidelines.txt"),
}
OWNERS = {"emma": ["Inkwell Books", "Cascade VPN"], "james": ["Cascade VPN"]}

# Each chat: agent, company, and the customer messages in order. Chosen to
# show the main behaviours: placeholders, a follow-up, an escalation, another
# language, and a signed message.
CHATS = [
    (
        "emma",
        "Inkwell Books",
        ["My parcel still hasn't arrived and the tracking hasn't moved in five days."],
    ),
    (
        "emma",
        "Inkwell Books",
        [
            "The book arrived with a torn cover. What can you do?",
            "I sent the photo two days ago and nobody has replied. I want to speak to a manager.",
        ],
    ),
    ("emma", "Inkwell Books", ["Do you offer gift wrapping with a handwritten note?"]),
    (
        "emma",
        "Cascade VPN",
        [
            "Creo que mi DNS tiene fugas: ipleak.net muestra mi proveedor real. ¿Qué hago?"
        ],
    ),
    (
        "james",
        "Cascade VPN",
        [
            "It says Connection Failed every time I try to connect. I already tried WireGuard.\n\nThanks,\nOliver"
        ],
    ),
    ("james", "Cascade VPN", ["My VPN keeps dropping every few minutes."]),
]

# A third agent with a lot of data, to try paging and scale. Its chats reuse
# the recorded replies above, so it costs nothing either.
BULK_AGENT = {"username": "demo", "first_name": "Demo", "last_name": "Agent"}
BULK_COMPANIES = [
    *(
        (name, "inkwell_books_guidelines.txt")
        for name in [
            "Northwind Books",
            "Paper Lantern Books",
            "Harbor Street Books",
            "Quill and Ink",
            "Old Mill Bookshop",
            "Chapter House",
            "Riverside Reads",
            "Foxglove Books",
            "Marble Arch Books",
            "Kestrel Books",
        ]
    ),
    *(
        (name, "cascade_vpn_guidelines.txt")
        for name in [
            "ShieldLink VPN",
            "Nimbus VPN",
            "Harborline VPN",
            "Quietnet",
            "Polar VPN",
            "Tunnelbird",
            "Lumen VPN",
            "Brightgate VPN",
            "Cobalt VPN",
            "Waypoint VPN",
        ]
    ),
]
BULK_CHATS_PER_COMPANY = 40
BULK_EXCHANGES_PER_CHAT = 50
DESCRIPTIONS = {
    "inkwell_books_guidelines.txt": "Online bookstore",
    "cascade_vpn_guidelines.txt": "Consumer VPN service",
}

EXCHANGE_FIELDS = [
    "customer_message",
    "reply",
    "steps",
    "citations",
    "verified",
    "needs_escalation",
    "context_mode",
    "chunk_positions",
    "model",
    "latency_ms",
    "input_tokens",
    "output_tokens",
    "cached_tokens",
]


class DemoDataError(Exception):
    pass


def load_data() -> dict:
    if not DATA_FILE.exists():
        raise DemoDataError("No demo data yet. Run `seed_demo --record` once.")
    data = json.loads(DATA_FILE.read_text())
    meta = data["embeddings"]
    if (meta["model"], meta["dimensions"]) != (
        settings.EMBEDDING_MODEL,
        settings.EMBEDDING_DIMENSIONS,
    ):
        raise DemoDataError(
            f"The stored embeddings are {meta['model']} at {meta['dimensions']} "
            f"dimensions, but settings use {settings.EMBEDDING_MODEL} at "
            f"{settings.EMBEDDING_DIMENSIONS}. Run `seed_demo --record`."
        )
    return data


@transaction.atomic
def seed(data: dict) -> dict:
    """Recreate the demo agents with their companies and chats. Other users
    and their data are not touched."""
    User = get_user_model()
    User.objects.filter(username__in=[a["username"] for a in AGENTS]).delete()

    users, companies = {}, {}
    for agent in AGENTS:
        user = User.objects.create_user(password=PASSWORD, **agent)
        users[user.username] = user
        for name in OWNERS[user.username]:
            description, filename = COMPANIES[name]
            company = Company.objects.create(
                owner=user, name=name, description=description
            )
            save_guideline(
                company,
                filename=filename,
                content=(EXAMPLES / filename).read_text(encoding="utf-8"),
                user=user,
                chunks=[GuidelineChunk(**chunk) for chunk in data["chunks"][filename]],
            )
            companies[(user.username, name)] = company

    # Oldest first, spread over the last two days so History looks natural.
    start = timezone.now() - timedelta(hours=40)
    for number, chat in enumerate(data["chats"]):
        company = companies[(chat["agent"], chat["company"])]
        guideline = company.guidelines.get()
        when = start + timedelta(hours=7 * number)
        conversation = Conversation.objects.create(
            company=company, created_by=users[chat["agent"]]
        )
        for turn, recorded in enumerate(chat["exchanges"]):
            exchange = Exchange.objects.create(
                conversation=conversation,
                guideline=guideline,
                status=Exchange.Status.OK,
                **{field: recorded[field] for field in EXCHANGE_FIELDS},
            )
            Exchange.objects.filter(pk=exchange.pk).update(
                created_at=when + timedelta(minutes=4 * turn)
            )
        Conversation.objects.filter(pk=conversation.pk).update(created_at=when)
    return {
        "agents": len(users),
        "companies": len(companies),
        "chats": len(data["chats"]),
    }


@contextmanager
def _keep_created_at(*models):
    """Let bulk_create keep the dates we set, instead of auto_now_add's now."""
    fields = [model._meta.get_field("created_at") for model in models]
    for field in fields:
        field.auto_now_add = False
    try:
        yield
    finally:
        for field in fields:
            field.auto_now_add = True


@transaction.atomic
def seed_bulk(data: dict) -> dict:
    """Recreate the `demo` agent: 20 companies, 40 chats each, 50 replies per
    chat, spread over the last 60 days. Replies are the recorded ones for
    that kind of company, so nothing calls the AI."""
    User = get_user_model()
    User.objects.filter(username=BULK_AGENT["username"]).delete()
    user = User.objects.create_user(password=PASSWORD, **BULK_AGENT)

    # The recorded replies for each guidelines file, in recording order, and
    # where each recorded chat began (a follow-up makes an odd first message).
    recorded = {filename: [] for filename in DESCRIPTIONS}
    starts = {filename: [] for filename in DESCRIPTIONS}
    for chat in data["chats"]:
        filename = COMPANIES[chat["company"]][1]
        starts[filename].append(len(recorded[filename]))
        recorded[filename].extend(chat["exchanges"])

    guidelines = {}
    for name, filename in BULK_COMPANIES:
        company = Company.objects.create(
            owner=user, name=name, description=DESCRIPTIONS[filename]
        )
        guidelines[company] = save_guideline(
            company,
            filename=filename,
            content=(EXAMPLES / filename).read_text(encoding="utf-8"),
            user=user,
            chunks=[GuidelineChunk(**chunk) for chunk in data["chunks"][filename]],
        )

    now = timezone.now()
    total = len(guidelines) * BULK_CHATS_PER_COMPANY
    step = timedelta(days=60) / total  # one chat every ~1.8 hours
    with _keep_created_at(Conversation, Exchange):
        # Oldest first, so chat numbers grow with time like real ones.
        conversations = Conversation.objects.bulk_create(
            Conversation(
                company=company,
                created_by=user,
                created_at=now - step * (number * len(guidelines) + index + 1),
            )
            for number in reversed(range(BULK_CHATS_PER_COMPANY))
            for index, company in reversed(list(enumerate(guidelines)))
        )
        # Each company starts one recorded chat further along, and each of
        # its chats one further again, so neighbouring rows in History differ
        # whether it lists one company or all of them.
        seen = {company: index for index, company in enumerate(guidelines)}
        exchanges = []
        for conversation in conversations:
            guideline = guidelines[conversation.company]
            replies = recorded[guideline.filename]
            first = starts[guideline.filename]
            offset = first[seen[conversation.company] % len(first)]
            seen[conversation.company] += 1
            turns = islice(cycle(replies), offset, None)
            for turn, reply in enumerate(islice(turns, BULK_EXCHANGES_PER_CHAT)):
                exchanges.append(
                    Exchange(
                        conversation=conversation,
                        guideline=guideline,
                        status=Exchange.Status.OK,
                        created_at=conversation.created_at
                        + timedelta(minutes=2 * turn),
                        **{field: reply[field] for field in EXCHANGE_FIELDS},
                    )
                )
        Exchange.objects.bulk_create(exchanges, batch_size=2000)
    return {"companies": len(guidelines), "chats": total, "exchanges": len(exchanges)}


def record(log=print) -> None:
    """Embed the sample files and run every chat through the real pipeline,
    then save the results. Costs a few cents; nothing stays in the database."""
    chunks = {}
    for _description, filename in COMPANIES.values():
        content = (EXAMPLES / filename).read_text(encoding="utf-8")
        chunks[filename] = [
            {
                "position": c.position,
                "heading": c.heading,
                "text": c.text,
                "token_estimate": c.token_estimate,
                "embedding": [round(float(x), 6) for x in c.embedding],
            }
            for c in index_text(content)
        ]
        log(f"Embedded {filename}: {len(chunks[filename])} chunks")
    data = {
        "embeddings": {
            "model": settings.EMBEDDING_MODEL,
            "dimensions": settings.EMBEDDING_DIMENSIONS,
        },
        "reply_model": settings.LLM_MODEL,
        "thinking_level": settings.LLM_THINKING_LEVEL,
        "chunks": chunks,
        "chats": [],
    }

    with transaction.atomic():
        seed({**data, "chats": []})
        User = get_user_model()
        for agent, company_name, messages in CHATS:
            user = User.objects.get(username=agent)
            company = Company.objects.get(owner=user, name=company_name)
            conversation, exchanges = None, []
            for message in messages:
                exchange = start_exchange(
                    user=user,
                    company=company,
                    message=message,
                    conversation=conversation,
                )
                if exchange.status != Exchange.Status.OK:
                    raise DemoDataError(
                        f"The AI failed on {message!r}: {exchange.error}"
                    )
                conversation = exchange.conversation
                exchanges.append({f: getattr(exchange, f) for f in EXCHANGE_FIELDS})
                log(
                    f"Recorded {agent}/{company_name}: {message[:50]!r} "
                    f"(verified={exchange.verified}, {exchange.latency_ms} ms)"
                )
            data["chats"].append(
                {"agent": agent, "company": company_name, "exchanges": exchanges}
            )
        transaction.set_rollback(True)

    DATA_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n")
    log(f"Saved {DATA_FILE.name}")
