from django.urls import path
from .views import EstimateCollectionView, EstimateDetailView, EstimateUpdateView, EstimateStatusView

app_name = 'estimates'
urlpatterns = [
    path('patients/<uuid:patient_id>/estimates/', EstimateCollectionView.as_view(), name='collection'),
    path('patients/<uuid:patient_id>/estimates/<uuid:estimate_id>/', EstimateDetailView.as_view(), name='detail'),
    path('patients/<uuid:patient_id>/estimates/<uuid:estimate_id>/update/', EstimateUpdateView.as_view(), name='update'),
    path('patients/<uuid:patient_id>/estimates/<uuid:estimate_id>/status/', EstimateStatusView.as_view(), name='status'),
]

# DIS Presupuestos 1.1: asociación explícita de aranceles vigentes.
from .tariff_views import EstimateTariffCatalogView, EstimateApplyTariffView
urlpatterns += [
    path('patients/<uuid:patient_id>/estimates/tariffs/',
         EstimateTariffCatalogView.as_view(), name='tariff-catalog'),
    path('patients/<uuid:patient_id>/estimates/<uuid:estimate_id>/apply-tariff/',
         EstimateApplyTariffView.as_view(), name='apply-tariff'),
]
