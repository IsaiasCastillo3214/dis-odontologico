"""Rutas de administración independientes de las API y del admin técnico."""
from django.urls import path
from .views import (
    AdministrationOverviewView, AdministrationOrganizationsView, AdministrationOrganizationDetailView,
    AdministrationBranchDetailView, AdministrationBranchesView, AdministrationUsersView,
    AdministrationUserDetailView, AdministrationEventsView,
)

urlpatterns = [
    path('overview/', AdministrationOverviewView.as_view(), name='admin-overview'),
    path('organizations/', AdministrationOrganizationsView.as_view(), name='admin-organizations'),
    path('organizations/<uuid:pk>/', AdministrationOrganizationDetailView.as_view(), name='admin-organization-detail'),
    path('branches/', AdministrationBranchesView.as_view(), name='admin-branches'),
    path('branches/<uuid:pk>/', AdministrationBranchDetailView.as_view(), name='admin-branch-detail'),
    path('users/', AdministrationUsersView.as_view(), name='admin-users'),
    path('users/<uuid:pk>/', AdministrationUserDetailView.as_view(), name='admin-user-detail'),
    path('events/', AdministrationEventsView.as_view(), name='admin-events'),
]
