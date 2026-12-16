from django.urls import path
from .views import CashOverviewView, CashSessionsView, CashCloseView, CashPaymentsView, CashVoidView

app_name = 'cash'
urlpatterns = [
    path('overview/', CashOverviewView.as_view(), name='overview'),
    path('sessions/', CashSessionsView.as_view(), name='sessions'),
    path('sessions/<uuid:session_id>/close/', CashCloseView.as_view(), name='close'),
    path('payments/', CashPaymentsView.as_view(), name='payments'),
    path('payments/<uuid:payment_id>/void/', CashVoidView.as_view(), name='void'),
]
