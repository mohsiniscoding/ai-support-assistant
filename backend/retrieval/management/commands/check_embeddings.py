import math

from django.core.management.base import BaseCommand, CommandError

from retrieval.embedders import EmbeddingError, get_embedder


def cosine(a, b):
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    return dot / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)))


class Command(BaseCommand):
    help = "Embed a few sentences with the configured provider and check the results."

    def handle(self, *args, **options):
        embedder = get_embedder()
        sections = [
            (
                "Shipping Issues",
                "Contact the courier and give the customer a new delivery date.",
            ),
            (
                "Damaged Product Received",
                "Ask for a photo and offer a replacement or refund.",
            ),
        ]
        try:
            documents = embedder.embed_documents(sections)
            query = embedder.embed_query("My parcel still hasn't arrived")
        except EmbeddingError as exc:
            raise CommandError(str(exc)) from exc

        self.stdout.write(f"Provider: {type(embedder).__name__}")
        self.stdout.write(f"Dimensions: {len(query)} (expected {embedder.dimensions})")
        shipping, damaged = (cosine(query, doc) for doc in documents)
        self.stdout.write(
            f'"My parcel still hasn\'t arrived" vs Shipping Issues: {shipping:.3f}'
        )
        self.stdout.write(
            f'"My parcel still hasn\'t arrived" vs Damaged Product: {damaged:.3f}'
        )
        if len(query) != embedder.dimensions:
            raise CommandError("Wrong number of dimensions.")
        if shipping > damaged:
            self.stdout.write(
                self.style.SUCCESS("OK: the related section scores higher.")
            )
        else:
            self.stdout.write(
                self.style.WARNING("The related section did not score higher.")
            )
