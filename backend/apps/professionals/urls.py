from rest_framework.routers import (
    DefaultRouter,
)

from .views import (
    ProfessionalViewSet,
    SpecialtyViewSet,
)


app_name = "professionals"


router = DefaultRouter()

router.register(
    "professionals",
    ProfessionalViewSet,
    basename="professional",
)

router.register(
    "specialties",
    SpecialtyViewSet,
    basename="specialty",
)


urlpatterns = router.urls