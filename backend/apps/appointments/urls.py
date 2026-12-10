
from django.urls import path
from rest_framework.routers import DefaultRouter

from .availability_views import (
    ProfessionalAvailabilityView,
)
from .views import (
    ProfessionalScheduleViewSet,
    ProfessionalUnavailabilityViewSet,
)


app_name = "appointments"

router = DefaultRouter()

router.register(
    "schedules",
    ProfessionalScheduleViewSet,
    basename="schedule",
)

router.register(
    "unavailabilities",
    ProfessionalUnavailabilityViewSet,
    basename="unavailability",
)


urlpatterns = [
    path(
        "availability/",
        ProfessionalAvailabilityView.as_view(),
        name="professional-availability",
    ),
] + router.urls
