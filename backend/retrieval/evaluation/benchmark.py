"""Retrieval benchmark: keyword vs vector vs hybrid search on a large file.

Retrieval only runs for files over FULL_FILE_MAX_TOKENS, so the sample files
are too small to test it. Instead, the real sample sections (the "needles")
are hidden in a large generated file full of look-alike sections (the
"haystack"), and each labelled customer message must find its real section.

Two kinds of filler: "unrelated" (the fair test; no filler section answers
any message) and "related" (look-alike sections on the same topics, which
count as misses even when a real file would accept them).
"""

import hashlib
import json
import random
import re
import uuid
from array import array
from dataclasses import dataclass, field
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction

from companies.models import Company, Guideline
from retrieval.chunking import normalise, split_into_chunks
from retrieval.embedders import document_prompt, query_prompt
from retrieval.indexing import save_chunks
from retrieval.management.commands.make_large_guidelines import generate_sections
from retrieval.models import GuidelineChunk
from retrieval.search import fuse, keyword_ranking, vector_ranking

EXAMPLES = settings.BASE_DIR.parent / "example_guidelines"
FILES = {
    "bookshop": EXAMPLES / "inkwell_books_guidelines.txt",
    "vpn": EXAMPLES / "cascade_vpn_guidelines.txt",
}
QUERIES = Path(__file__).with_name("queries.json")
CACHE_DIR = EXAMPLES / "generated"
SECTION_START = re.compile(r"^(\d+)\. \S", re.MULTILINE)
METHODS = ["keyword", "vector", "hybrid"]


# Filler for the fair benchmark: support topics that no labelled message is
# about, so only the hidden real section is a correct answer.
UNRELATED_TOPICS = [
    "Table Reservations",
    "Menu Allergens",
    "Gym Class Timetable",
    "Locker Rules",
    "Pet Grooming Appointments",
    "Plant Watering Advice",
    "Museum Opening Hours",
    "Parking Permits",
    "Recipe Substitutions",
    "Hiking Trail Conditions",
    "Swimming Pool Etiquette",
    "Wedding Venue Tours",
    "Choir Rehearsals",
    "Library Study Rooms",
    "Bike Storage",
    "Garden Allotments",
    "Dress Code",
    "Noise Complaints",
    "Lost Umbrellas",
    "Photography Rules",
]
UNRELATED_PLACES = [
    "Riverside Branch",
    "Old Town Hall",
    "North Campus",
    "Harbour Club",
    "Hilltop Centre",
    "Market Square",
    "Lakeside Park",
    "Station Road",
]
UNRELATED_STEPS = [
    "Thank the guest for asking and explain the house rules for {topic}.",
    "Share the opening times of the {place} and the busiest hours.",
    "Remind the guest that pets must stay on a lead near the {place}.",
    "Suggest booking a slot at the front desk at least {n} days ahead.",
    "Explain that umbrellas and coats can be left at the cloakroom.",
    "Point the guest to the noticeboard by the main entrance.",
    "Ask the guest which day suits them and note it in the visitor book.",
    "Mention the quiet hours between {n} pm and 8 am.",
    "Offer a printed map of the {place} and nearby walking routes.",
    "Pass gardening questions to the volunteer on duty.",
]


def unrelated_sections(size_bytes: int, seed: int = 42):
    """Numbered sections on unrelated topics, until the next would pass size_bytes."""
    rng = random.Random(seed)
    written, number = 0, 0
    while True:
        topic, place = rng.choice(UNRELATED_TOPICS), rng.choice(UNRELATED_PLACES)
        steps = [
            step.format(topic=topic.lower(), place=place, n=rng.randint(2, 9))
            for step in rng.sample(UNRELATED_STEPS, rng.randint(4, 7))
        ]
        lines = [f"{number + 1}. {topic}: {place}", "Approach to solve:"]
        lines += [f"- {step}" for step in steps]
        lines += [
            "",
            "Sample reply:",
            f"Hello, thanks for asking about {topic.lower()} "
            f"at the {place}. {steps[0]}",
            "",
        ]
        text = "\n".join(lines) + "\n"
        size = len(text.encode())
        if written + size > size_bytes:
            return
        yield text
        written += size
        number += 1


def real_sections() -> dict[tuple[str, int], str]:
    """{("vpn", 5): "5. IP or DNS Leak Concerns\n..."} from the sample files."""
    sections = {}
    for name, path in FILES.items():
        text = path.read_text(encoding="utf-8")
        starts = list(SECTION_START.finditer(text))
        for match, following in zip(starts, [*starts[1:], None], strict=True):
            end = following.start() if following else len(text)
            sections[(name, int(match.group(1)))] = text[match.start() : end].strip()
    return sections


def heading_line(section_text: str) -> str:
    return normalise(section_text.splitlines()[0]).strip()


def build_haystack(filler: list[str], needles: list[str]) -> str:
    """Spread the needles evenly through the filler sections."""
    parts = list(filler)
    step = len(parts) // (len(needles) + 1)
    for index, needle in reversed(list(enumerate(needles, start=1))):
        parts.insert(index * step, needle.rstrip() + "\n\n")
    return "".join(parts)


def chunk_contains(chunk, heading: str) -> bool:
    """A chunk holds a section if the heading is one of its packed headings
    or one of its lines (single-section chunks keep the heading separately)."""
    headings = {normalise(h).strip() for h in chunk.heading.split("; ")}
    lines = {normalise(line).strip() for line in chunk.text.splitlines()}
    return heading in headings or heading in lines


class CachedEmbedder:
    """Keeps vectors on disk, keyed by the exact prompt, model and dimensions.

    The first 10 MB run costs about the same as one 10 MB upload; reruns,
    and chunks that did not change, cost nothing.
    """

    SAVE_EVERY = 1000

    def __init__(self, embedder, directory: Path = CACHE_DIR):
        self.embedder = embedder
        self.dimensions = embedder.dimensions
        stem = f"embedding-cache-{settings.EMBEDDING_MODEL}-{self.dimensions}"
        self.index_path = directory / f"{stem}.json"
        self.vectors_path = directory / f"{stem}.f32"
        self.index: dict[str, int] = {}
        self.vectors = array("f")
        if self.index_path.exists() and self.vectors_path.exists():
            self.index = json.loads(self.index_path.read_text())
            self.vectors.frombytes(self.vectors_path.read_bytes())
        self.hits = self.misses = 0

    @staticmethod
    def key(prompt: str) -> str:
        return hashlib.sha256(prompt.encode()).hexdigest()

    def get(self, key):
        row = self.index[key] * self.dimensions
        return list(self.vectors[row : row + self.dimensions])

    def add(self, keys, vectors):
        for key, vector in zip(keys, vectors, strict=True):
            if key not in self.index:
                self.index[key] = len(self.vectors) // self.dimensions
                self.vectors.extend(vector)
        self.index_path.parent.mkdir(parents=True, exist_ok=True)
        self.index_path.write_text(json.dumps(self.index))
        self.vectors_path.write_bytes(self.vectors.tobytes())

    def embed_documents(self, items):
        keys = [self.key(document_prompt(h, t)) for h, t in items]
        missing = {k: item for k, item in zip(keys, items, strict=True)}
        missing = {k: item for k, item in missing.items() if k not in self.index}
        self.misses += len(missing)
        self.hits += len(keys) - len(missing)
        # Save every SAVE_EVERY chunks, so a failed run (for example a 429)
        # resumes where it stopped instead of paying again.
        pending = list(missing.items())
        for start in range(0, len(pending), self.SAVE_EVERY):
            batch = pending[start : start + self.SAVE_EVERY]
            vectors = self.embedder.embed_documents([item for _, item in batch])
            self.add([key for key, _ in batch], vectors)
        return [self.get(k) for k in keys]

    def embed_query(self, text):
        key = self.key(query_prompt(text))
        if key not in self.index:
            self.misses += 1
            self.add([key], [self.embedder.embed_query(text)])
        else:
            self.hits += 1
        return self.get(key)


@dataclass
class Result:
    query: dict
    ranks: dict[str, int | None] = field(default_factory=dict)  # None: not found


def rank_of(ranking: list[int], targets: set[int]) -> int | None:
    for rank, chunk_id in enumerate(ranking, start=1):
        if chunk_id in targets:
            return rank
    return None


def summarise(results: list[Result], method: str, ks=(1, 3, 12)) -> dict:
    ranks = [r.ranks[method] for r in results]
    summary = {f"hit@{k}": sum(1 for x in ranks if x and x <= k) for k in ks}
    summary["mrr"] = sum(1 / x for x in ranks if x) / len(ranks) if ranks else 0.0
    return summary


def run(
    *,
    embedder,
    size_mb: float,
    candidates: int,
    filler_kind: str = "unrelated",
    pack_sections: bool = True,
    seed: int = 42,
    log=print,
):
    """Build the haystack, index it in a rolled-back transaction, and rank
    every query with each method. Returns (results, chunk count)."""
    sections = real_sections()
    queries = json.loads(QUERIES.read_text())
    needles = list(sections.values())
    budget = int(size_mb * 1024 * 1024) - sum(len(n.encode()) for n in needles)
    make_filler = (
        unrelated_sections if filler_kind == "unrelated" else generate_sections
    )
    filler = list(make_filler(max(budget, 0), seed))
    text = build_haystack(filler, needles)
    chunks = split_into_chunks(
        text,
        target_tokens=settings.CHUNK_TARGET_TOKENS,
        max_tokens=settings.CHUNK_MAX_TOKENS,
        overlap_tokens=settings.CHUNK_OVERLAP_TOKENS,
        pack_sections=pack_sections,
    )
    log(
        f"Haystack: {len(filler):,} filler + {len(needles)} real sections, "
        f"{len(text.encode()) / 1024 / 1024:.2f} MB, {len(chunks):,} chunks"
    )
    vectors = embedder.embed_documents([(c.heading, c.text) for c in chunks])

    results = []
    with transaction.atomic():
        owner = get_user_model().objects.create(username=f"benchmark-{uuid.uuid4()}")
        company = Company.objects.create(owner=owner, name="Retrieval benchmark")
        guideline = Guideline.objects.create(
            company=company, filename="benchmark.txt", content="", version=1
        )
        rows = [
            GuidelineChunk(
                guideline=guideline,
                position=c.position,
                heading=c.heading,
                text=c.text,
                token_estimate=c.token_estimate,
                embedding=v,
            )
            for c, v in zip(chunks, vectors, strict=True)
        ]
        save_chunks(guideline, rows)
        ids = list(
            GuidelineChunk.objects.filter(guideline=guideline)
            .order_by("position")
            .values_list("id", flat=True)
        )
        for query in queries:
            heading = heading_line(sections[(query["file"], query["section"])])
            targets = {
                chunk_id
                for chunk_id, chunk in zip(ids, chunks, strict=True)
                if chunk_contains(chunk, heading)
            }
            assert targets, f"needle not found in any chunk: {heading}"
            message = query["message"]
            keywords = keyword_ranking(guideline, message, candidates)
            vector = embedder.embed_query(message)
            vector_ids = vector_ranking(guideline, message, candidates, vector)
            hybrid = fuse(vector_ids, keywords)
            results.append(
                Result(
                    query=query,
                    ranks={
                        "keyword": rank_of(keywords, targets),
                        "vector": rank_of(vector_ids, targets),
                        "hybrid": rank_of(hybrid, targets),
                    },
                )
            )
        transaction.set_rollback(True)  # leave no benchmark data behind
    return results, len(chunks)
