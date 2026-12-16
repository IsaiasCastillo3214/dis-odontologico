from django.urls import path
from .views import (
    EligiblePatientsView, ClinicalHistoryView, ClinicalNotesView,
    ClinicalNoteAmendmentView, ClinicalAuditView, ClinicalAppointmentsView,
)

app_name = 'clinical'
urlpatterns = [
    path('eligible-patients/', EligiblePatientsView.as_view(), name='eligible-patients'),
    path('patients/<uuid:patient_id>/history/', ClinicalHistoryView.as_view(), name='history'),
    path('patients/<uuid:patient_id>/audit/', ClinicalAuditView.as_view(), name='audit'),
    path('patients/<uuid:patient_id>/appointments/', ClinicalAppointmentsView.as_view(), name='appointments'),
    path('patients/<uuid:patient_id>/notes/', ClinicalNotesView.as_view(), name='notes'),
    path('notes/<uuid:note_id>/amendments/', ClinicalNoteAmendmentView.as_view(), name='amendment'),
]
