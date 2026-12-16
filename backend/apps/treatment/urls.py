from django.urls import path
from .views import (
    TreatmentOverviewView, DiagnosisCreateView, DiagnosisStatusView,
    PlanCreateView, PlanStatusView, PlanItemCreateView, PlanItemStatusView,
)

app_name = 'treatment'
urlpatterns = [
    path('patients/<uuid:patient_id>/treatment/', TreatmentOverviewView.as_view(), name='overview'),
    path('patients/<uuid:patient_id>/treatment/diagnoses/', DiagnosisCreateView.as_view(), name='diagnoses'),
    path('patients/<uuid:patient_id>/treatment/diagnoses/<uuid:diagnosis_id>/status/', DiagnosisStatusView.as_view(), name='diagnosis-status'),
    path('patients/<uuid:patient_id>/treatment/plans/', PlanCreateView.as_view(), name='plans'),
    path('patients/<uuid:patient_id>/treatment/plans/<uuid:plan_id>/status/', PlanStatusView.as_view(), name='plan-status'),
    path('patients/<uuid:patient_id>/treatment/plans/<uuid:plan_id>/items/', PlanItemCreateView.as_view(), name='items'),
    path('patients/<uuid:patient_id>/treatment/plans/<uuid:plan_id>/items/<uuid:item_id>/status/', PlanItemStatusView.as_view(), name='item-status'),
]
