"""Rutas de Administración 1.1, sin modificar las rutas de Administración 1.0."""
from django.urls import path
from .views import (
    ProfessionalsView, ProfessionalDetailView, SpecialtiesView, SpecialtyDetailView,
    ServicesView, ServiceDetailView, TariffsView, TariffDetailView,
)

urlpatterns = [
    path('professionals/', ProfessionalsView.as_view(), name='catalog-professionals'),
    path('professionals/<uuid:pk>/', ProfessionalDetailView.as_view(), name='catalog-professional-detail'),
    path('specialties/', SpecialtiesView.as_view(), name='catalog-specialties'),
    path('specialties/<uuid:pk>/', SpecialtyDetailView.as_view(), name='catalog-specialty-detail'),
    path('services/', ServicesView.as_view(), name='catalog-services'),
    path('services/<uuid:pk>/', ServiceDetailView.as_view(), name='catalog-service-detail'),
    path('tariffs/', TariffsView.as_view(), name='catalog-tariffs'),
    path('tariffs/<uuid:pk>/', TariffDetailView.as_view(), name='catalog-tariff-detail'),
]
