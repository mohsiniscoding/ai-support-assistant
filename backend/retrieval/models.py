from django.contrib.postgres.indexes import GinIndex
from django.contrib.postgres.search import SearchVectorField
from django.db import models
from pgvector.django import HnswIndex, VectorField

# Must match settings.EMBEDDING_DIMENSIONS; changing it means re-embedding.
EMBEDDING_DIMENSIONS = 768


class GuidelineChunk(models.Model):
    """One searchable piece of a guidelines version."""

    guideline = models.ForeignKey(
        "companies.Guideline", models.CASCADE, related_name="chunks"
    )
    position = models.PositiveIntegerField()
    heading = models.CharField(max_length=255, blank=True)
    text = models.TextField()
    token_estimate = models.PositiveIntegerField()
    embedding = VectorField(dimensions=EMBEDDING_DIMENSIONS)
    search_vector = SearchVectorField(null=True, editable=False)

    class Meta:
        ordering = ["guideline", "position"]
        constraints = [
            models.UniqueConstraint(
                fields=["guideline", "position"], name="unique_chunk_position"
            ),
        ]
        indexes = [
            HnswIndex(
                name="chunk_embedding_hnsw",
                fields=["embedding"],
                m=16,
                ef_construction=64,
                opclasses=["vector_cosine_ops"],
            ),
            GinIndex(fields=["search_vector"], name="chunk_search_gin"),
        ]

    def __str__(self):
        return f"{self.guideline} #{self.position} {self.heading}"
