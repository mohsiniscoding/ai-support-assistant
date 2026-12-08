from django.db import transaction
from django.db.models import Count, Max, OuterRef, Subquery
from django.db.models.functions import Lower

from retrieval.indexing import index_text, save_chunks

from .models import Company, Guideline


def company_list():
    """Companies with their conversation count and current guidelines."""
    latest = Guideline.objects.filter(company=OuterRef("pk")).order_by("-version")
    return Company.objects.annotate(
        conversation_count=Count("conversations"),
        guidelines_filename=Subquery(latest.values("filename")[:1]),
        guidelines_version=Subquery(latest.values("version")[:1]),
        guidelines_updated_at=Subquery(latest.values("created_at")[:1]),
    ).order_by(Lower("name"))


def companies_for(user):
    """The companies this user may see and manage: the ones they created.

    Every company lookup goes through here, so access rules live in one place.
    """
    return company_list().filter(owner=user)


def add_guideline(company, *, filename, content, user):
    """Index the text, then store it as the company's next version."""
    chunks = index_text(content)  # slow: runs before the transaction
    return save_guideline(
        company, filename=filename, content=content, user=user, chunks=chunks
    )


def create_company(*, name, description, filename, content, user):
    """Create a company owned by user, with its first guidelines version."""
    chunks = index_text(content)  # slow: runs before the transaction
    with transaction.atomic():
        company = Company.objects.create(owner=user, name=name, description=description)
        save_guideline(
            company, filename=filename, content=content, user=user, chunks=chunks
        )
    return company


@transaction.atomic
def save_guideline(company, *, filename, content, user, chunks):
    # Lock the company row so uploads for one company take turns.
    Company.objects.select_for_update().get(pk=company.pk)
    last = company.guidelines.aggregate(Max("version"))["version__max"] or 0
    guideline = company.guidelines.create(
        version=last + 1,
        filename=filename,
        content=content,
        uploaded_by=user,
        token_estimate=sum(chunk.token_estimate for chunk in chunks),
    )
    save_chunks(guideline, chunks)
    return guideline
