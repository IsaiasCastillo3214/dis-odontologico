from django.urls import path
from rest_framework.routers import (
    DefaultRouter,
)

from .views import (
    CsrfTokenView,
    CurrentUserView,
    LoginView,
    LogoutView,
    MembershipViewSet,
    MyOrganizationsView,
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


urlpatterns = [
    path(
        "auth/csrf/",
        CsrfTokenView.as_view(),
        name="auth-csrf",
    ),

    path(
        "auth/login/",
        LoginView.as_view(),
        name="auth-login",
    ),

    path(
        "auth/logout/",
        LogoutView.as_view(),
        name="auth-logout",
    ),

    path(
        "auth/me/",
        CurrentUserView.as_view(),
        name="auth-me",
    ),

    path(
        "my-organizations/",
        MyOrganizationsView.as_view(),
        name="my-organizations",
    ),
]

urlpatterns += router.urls