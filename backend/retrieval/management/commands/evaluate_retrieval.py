"""Compare keyword, vector and hybrid search on a large guidelines file.

uv run python manage.py evaluate_retrieval            # 10 MB, the upload limit
uv run python manage.py evaluate_retrieval --size-mb 2

The real sample sections are hidden in a generated file of unrelated
sections (--filler related uses look-alike ones); each labelled message must
find its real section. --no-pack keeps one section per chunk. Embeddings are
cached in example_guidelines/generated/, so only the first run costs money
(about $0.55 for 10 MB). Nothing is saved to the database.
"""

import time
from collections import defaultdict

from django.conf import settings
from django.core.management.base import BaseCommand

from retrieval.embedders import get_embedder
from retrieval.evaluation.benchmark import (
    METHODS,
    CachedEmbedder,
    run,
    summarise,
)


class Command(BaseCommand):
    help = "Measure how often each search method finds the right section."

    def add_arguments(self, parser):
        parser.add_argument("--size-mb", type=float, default=10)
        parser.add_argument("--top-k", type=int, default=settings.RETRIEVAL_TOP_K)
        parser.add_argument(
            "--no-cache", action="store_true", help="Embed everything again."
        )
        parser.add_argument(
            "--filler",
            choices=["unrelated", "related"],
            default="unrelated",
            help="unrelated: only the real section is correct (default).",
        )
        parser.add_argument(
            "--no-pack",
            action="store_true",
            help="One section per chunk instead of packing small sections.",
        )

    def handle(self, *args, size_mb, top_k, no_cache, filler, no_pack, **options):
        embedder = get_embedder()
        cache = None
        if settings.EMBEDDINGS_PROVIDER != "fake" and not no_cache:
            embedder = cache = CachedEmbedder(embedder)
        started = time.monotonic()
        results, _chunks = run(
            embedder=embedder,
            size_mb=size_mb,
            candidates=max(settings.RETRIEVAL_CANDIDATES, top_k),
            filler_kind=filler,
            pack_sections=not no_pack,
            log=self.stdout.write,
        )
        ks = (1, 3, top_k)
        total = len(results)

        self.stdout.write(f"\n{total} messages, top {top_k} chunks sent to the AI")
        self.stdout.write(
            f"{'method':<9}"
            + "".join(f"{'hit@' + str(k):>9}" for k in ks)
            + f"{'MRR':>8}"
        )
        for method in METHODS:
            summary = summarise(results, method, ks)
            hits = "".join(f"{summary[f'hit@{k}']:>5}/{total:<3}" for k in ks)
            self.stdout.write(f"{method:<9}{hits}{summary['mrr']:>8.2f}")

        by_kind = defaultdict(list)
        for result in results:
            by_kind[result.query["kind"]].append(result)
        self.stdout.write(f"\nFound in the top {top_k}, by kind of message:")
        for kind, group in sorted(by_kind.items()):
            line = ", ".join(
                f"{method} {summarise(group, method, (top_k,))[f'hit@{top_k}']}"
                f"/{len(group)}"
                for method in METHODS
            )
            self.stdout.write(f"  {kind:<11}{line}")

        self.stdout.write(
            "\nRank of the right chunk (- means not among the candidates):"
        )
        for result in results:
            ranks = "  ".join(f"{m} {result.ranks[m] or '-':>2}" for m in METHODS)
            mark = "" if (result.ranks["hybrid"] or 99) <= top_k else "  <- missed"
            self.stdout.write(f"  {ranks}   {result.query['message'][:55]}{mark}")
        if cache:
            self.stdout.write(
                f"\nEmbeddings: {cache.hits:,} from cache, {cache.misses:,} new"
            )
        self.stdout.write(f"Took {time.monotonic() - started:.0f}s")
