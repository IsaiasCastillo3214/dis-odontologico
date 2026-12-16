from django.contrib import admin
from django.urls import include, path


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/", include("apps.core.urls")),
    path("api/v1/", include("apps.organizations.urls")),
    path("api/v1/", include("apps.accounts.urls")),
    path("api/v1/", include("apps.professionals.urls")),
    path("api/v1/", include("apps.appointments.urls")),
    path("api/v1/", include("apps.patients.urls")),
    path("api/v1/", include("apps.bookings.urls")),
]

# DIS Horarios 4.0 - API independiente.
from django.urls import include as _dis_schedule_include, path as _dis_schedule_path
urlpatterns += [
    _dis_schedule_path("api/v1/", _dis_schedule_include("apps.appointments.schedule_management_urls")),
]

# Ficha Clínica 1.0 - endpoints clínicos protegidos.
from django.urls import include as _clinical_include, path as _clinical_path
urlpatterns += [_clinical_path("api/v1/clinical/", _clinical_include("apps.clinical.urls"))]
