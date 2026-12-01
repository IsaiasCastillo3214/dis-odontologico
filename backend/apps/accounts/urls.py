from rest_framework.routers import (
    DefaultRouter,
)

from .views import (
    MembershipViewSet,
    RoleViewSet,
)


app_name = "accounts"


router = DefaultRouter()

router.register(
    "roles",
    RoleViewSet,
    basename="role",
)

router.register(
    "memberships",
    MembershipViewSet,
    basename="membership",
)


urlpatterns = router.urls