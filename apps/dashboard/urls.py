from django.urls import path
from . import views

app_name = "dashboard"

urlpatterns = [
    path("", views.dashboard_index, name="index"),
    path("practitioner/", views.practitioner_dashboard, name="practitioner"),
    path("export/csv/", views.export_children_csv, name="export_csv"),
    path("export/pdf/", views.export_pdf_report, name="export_pdf"),
]
