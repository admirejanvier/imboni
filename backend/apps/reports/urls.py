from django.urls import path

from . import views

urlpatterns = [
    path("summary/", views.summary, name="report-summary"),
    path("breakdown/", views.breakdown, name="report-breakdown"),
    path("breakdown.csv", views.breakdown_csv, name="report-breakdown-csv"),
]
