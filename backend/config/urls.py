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

# Odontograma 1.0: URL clínica independiente; no modifica las rutas existentes.
from django.urls import include as _odontogram_include, path as _odontogram_path
urlpatterns += [_odontogram_path("api/v1/clinical/", _odontogram_include("apps.odontogram.urls"))]

# Diagnósticos y planes: rutas clínicas propias, sin alterar las anteriores.
from django.urls import include as _treatment_include, path as _treatment_path
urlpatterns += [_treatment_path("api/v1/clinical/", _treatment_include("apps.treatment.urls"))]

# Presupuestos: rutas del módulo independiente.
from django.urls import include as _est_include, path as _est_path
urlpatterns += [_est_path("api/v1/clinical/", _est_include("apps.estimates.urls"))]

# DIS Administración 1.0 — rutas específicas.
from django.urls import include as _admin_include, path as _admin_path
urlpatterns += [_admin_path("api/v1/administration/", _admin_include("apps.administration.urls"))]

# DIS Administración 1.1 (rutas separadas).
from django.urls import include as _catalog_include, path as _catalog_path
urlpatterns += [_catalog_path("api/v1/administration/catalog/", _catalog_include("apps.admin_catalog.urls"))]

# Caja 1.0 (ruta separada)
from django.urls import path as _cash_path, include as _cash_include
urlpatterns += [_cash_path("api/v1/cash/", _cash_include("apps.cash.urls"))]

# Agendas 1.2 · API de retenciones y sillones
urlpatterns.append(path("api/v1/", include("apps.agenda_resources.urls")))
