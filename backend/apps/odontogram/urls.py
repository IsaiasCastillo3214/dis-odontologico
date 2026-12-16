from django.urls import path
from .views import DentalChartView

app_name = 'odontogram'
urlpatterns = [
    path('patients/<uuid:patient_id>/odontogram/', DentalChartView.as_view(), name='patient-odontogram'),
]
