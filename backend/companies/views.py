from django.shortcuts import get_object_or_404
from rest_framework import generics, status
from rest_framework.exceptions import APIException
from rest_framework.response import Response
from rest_framework.views import APIView

from retrieval.embedders import EmbeddingError

from .serializers import (
    CompanyCreateSerializer,
    CompanySerializer,
    GuidelineUploadSerializer,
)
from .services import add_guideline, companies_for, create_company


class IndexingFailed(APIException):
    status_code = 503
    default_detail = "Couldn't index the guidelines. Please try again."
    default_code = "indexing_failed"


def company_response(company, user, status_code):
    company = companies_for(user).get(pk=company.pk)
    return Response(CompanySerializer(company).data, status=status_code)


class CompanyListView(generics.ListAPIView):
    serializer_class = CompanySerializer

    def get_queryset(self):
        return companies_for(self.request.user)

    def post(self, request):
        serializer = CompanyCreateSerializer(
            data=request.data, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            company = create_company(
                name=data["name"],
                description=data.get("description", ""),
                user=request.user,
                **data["file"],
            )
        except EmbeddingError as exc:
            raise IndexingFailed() from exc
        return company_response(company, request.user, status.HTTP_201_CREATED)


class CompanyDetailView(generics.RetrieveUpdateAPIView):
    serializer_class = CompanySerializer
    http_method_names = ["get", "patch", "head", "options"]

    def get_queryset(self):
        # Another agent's company is not in this queryset, so it gives 404.
        return companies_for(self.request.user)


class GuidelineUploadView(APIView):
    def post(self, request, pk):
        company = get_object_or_404(companies_for(request.user), pk=pk)
        serializer = GuidelineUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            add_guideline(
                company, user=request.user, **serializer.validated_data["file"]
            )
        except EmbeddingError as exc:
            raise IndexingFailed() from exc
        return company_response(company, request.user, status.HTTP_201_CREATED)
