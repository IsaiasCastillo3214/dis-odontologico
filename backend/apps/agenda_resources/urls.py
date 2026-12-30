from django.urls import path
from .views import (
    SettingsView, ChairsView, ChairDetailView, AssignmentsView, AssignmentDetailView,
    AvailabilityView, MonthView, HoldView, HoldDetailView, MySchedulesView,
)

urlpatterns = [
    path('agenda-resources/settings/', SettingsView.as_view(), name='agenda-chair-settings'),
    path('agenda-resources/chairs/', ChairsView.as_view(), name='agenda-chairs'),
    path('agenda-resources/chairs/<uuid:pk>/', ChairDetailView.as_view(), name='agenda-chair-detail'),
    path('agenda-resources/assignments/', AssignmentsView.as_view(), name='agenda-chair-assignments'),
    path('agenda-resources/assignments/<uuid:pk>/', AssignmentDetailView.as_view(), name='agenda-chair-assignment-detail'),
    path('agenda-resources/availability/', AvailabilityView.as_view(), name='agenda-resources-availability'),
    path('agenda-resources/month/', MonthView.as_view(), name='agenda-resources-month'),
    path('agenda-resources/holds/', HoldView.as_view(), name='agenda-holds'),
    path('agenda-resources/holds/<uuid:pk>/', HoldDetailView.as_view(), name='agenda-hold-detail'),
    path('agenda-resources/my-schedules/', MySchedulesView.as_view(), name='agenda-own-schedules'),
]
