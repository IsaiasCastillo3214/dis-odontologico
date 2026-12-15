"""Rutas aisladas para configurar las jornadas desde el frontend."""
from django.urls import path
from .schedule_management_api import (
    BlockDetailView, BlockListView, BlockReasonChoicesView, ScheduleDetailView, ScheduleListView,
)

urlpatterns = [
    path('schedule-management/schedules/', ScheduleListView.as_view(), name='dis-schedule-list'),
    path('schedule-management/schedules/<uuid:pk>/', ScheduleDetailView.as_view(), name='dis-schedule-detail'),
    path('schedule-management/block-reasons/', BlockReasonChoicesView.as_view(), name='dis-block-reasons'),
    path('schedule-management/blocks/', BlockListView.as_view(), name='dis-block-list'),
    path('schedule-management/blocks/<uuid:pk>/', BlockDetailView.as_view(), name='dis-block-detail'),
]
