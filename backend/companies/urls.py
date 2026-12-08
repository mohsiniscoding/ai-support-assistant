from django.urls import path

from .views import CompanyDetailView, CompanyListView, GuidelineUploadView

urlpatterns = [
    path("", CompanyListView.as_view(), name="company-list"),
    path("<int:pk>/", CompanyDetailView.as_view(), name="company-detail"),
    path(
        "<int:pk>/guidelines/", GuidelineUploadView.as_view(), name="guideline-upload"
    ),
]
