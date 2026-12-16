from django.urls import path
from .views import EstimateCollectionView, EstimateDetailView, EstimateUpdateView, EstimateStatusView

app_name = 'estimates'
urlpatterns = [
    path('patients/<uuid:patient_id>/estimates/', EstimateCollectionView.as_view(), name='collection'),
    path('patients/<uuid:patient_id>/estimates/<uuid:estimate_id>/', EstimateDetailView.as_view(), name='detail'),
    path('patients/<uuid:patient_id>/estimates/<uuid:estimate_id>/update/', EstimateUpdateView.as_view(), name='update'),
    path('patients/<uuid:patient_id>/estimates/<uuid:estimate_id>/status/', EstimateStatusView.as_view(), name='status'),
]
