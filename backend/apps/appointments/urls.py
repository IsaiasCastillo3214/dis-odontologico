from rest_framework.routers import (
    DefaultRouter,
)

from .views import (
    ProfessionalScheduleViewSet,
)


app_name = "appointments"


router = DefaultRouter()

router.register(
    "schedules",
    ProfessionalScheduleViewSet,
    basename="schedule",
)


urlpatterns = router.urls