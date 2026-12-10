from rest_framework.routers import DefaultRouter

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

urlpatterns = router.urls