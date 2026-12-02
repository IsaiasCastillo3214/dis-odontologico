from django.contrib.auth import (
    authenticate,
    login as django_login,
    logout as django_logout,
)
from django.db.models import Q
from django.middleware.csrf import get_token
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect

from rest_framework import (
    permissions,
    status,
    viewsets,
)
from rest_framework.authentication import (
    SessionAuthentication,
)
from rest_framework.exceptions import (
    AuthenticationFailed,
    PermissionDenied,
)
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.organizations.models import Organization

from .models import Membership, Role
from .permissions import IsOrganizationAdmin
from .serializers import (
    CurrentUserSerializer,
    LoginSerializer,
    MembershipReadSerializer,
    MembershipWriteSerializer,
    MyOrganizationSerializer,
    RoleSerializer,
)
from .services import (
    get_membership_accessible_branches,
    get_user_active_memberships,
    user_is_organization_admin,
)


class CsrfTokenView(APIView):
    """
    Entrega un token CSRF para operaciones
    realizadas mediante autenticación por sesión.
    """

    authentication_classes = []

    permission_classes = [
        permissions.AllowAny,
    ]

    def get(
        self,
        request,
    ):
        return Response(
            {
                "csrf_token": get_token(
                    request
                )
            },
            status=status.HTTP_200_OK,
        )


@method_decorator(
    csrf_protect,
    name="dispatch",
)
class LoginView(APIView):
    """
    Inicio de sesión propio del DIS.

    El usuario no necesita ser staff ni superusuario.
    """

    authentication_classes = []

    permission_classes = [
        permissions.AllowAny,
    ]

    def post(
        self,
        request,
    ):
        serializer = LoginSerializer(
            data=request.data
        )

        serializer.is_valid(
            raise_exception=True
        )

        username = (
            serializer.validated_data[
                "username"
            ]
        )

        password = (
            serializer.validated_data[
                "password"
            ]
        )

        user = authenticate(
            request=request,
            username=username,
            password=password,
        )

        if user is None:
            raise AuthenticationFailed(
                "Usuario o contraseña incorrectos."
            )

        if not user.is_active:
            raise AuthenticationFailed(
                "La cuenta de usuario se encuentra inactiva."
            )

        django_login(
            request,
            user,
        )

        # Django rota el token CSRF al iniciar sesión.
        # Entregamos el nuevo token para que el frontend
        # pueda utilizarlo en los siguientes POST/PATCH.
        csrf_token = get_token(
            request
        )

        user_serializer = (
            CurrentUserSerializer(
                user
            )
        )

        return Response(
            {
                "message": (
                    "Sesión iniciada correctamente."
                ),
                "csrf_token": csrf_token,
                "user": user_serializer.data,
            },
            status=status.HTTP_200_OK,
        )


class LogoutView(APIView):
    """
    Cierra la sesión actual del usuario.
    """

    authentication_classes = [
        SessionAuthentication,
    ]

    permission_classes = [
        permissions.IsAuthenticated,
    ]

    def post(
        self,
        request,
    ):
        django_logout(
            request
        )

        return Response(
            {
                "message": (
                    "Sesión cerrada correctamente."
                )
            },
            status=status.HTTP_200_OK,
        )


class CurrentUserView(APIView):
    """
    Devuelve la identidad del usuario
    actualmente autenticado.
    """

    authentication_classes = [
        SessionAuthentication,
    ]

    permission_classes = [
        permissions.IsAuthenticated,
    ]

    def get(
        self,
        request,
    ):
        serializer = CurrentUserSerializer(
            request.user
        )

        return Response(
            serializer.data,
            status=status.HTTP_200_OK,
        )


class RoleViewSet(
    viewsets.ReadOnlyModelViewSet
):
    """
    Los roles activos del sistema pueden consultarse,
    pero no modificarse mediante esta API.
    """

    serializer_class = RoleSerializer

    permission_classes = [
        permissions.IsAuthenticated,
    ]

    def get_queryset(self):
        return Role.objects.filter(
            is_active=True
        ).order_by(
            "name"
        )


class MembershipViewSet(
    viewsets.ModelViewSet
):
    """
    Gestión de membresías.

    Un administrador puede visualizar y administrar
    membresías únicamente dentro de organizaciones
    donde posee el rol ADMIN.

    Los superusuarios tienen acceso global.
    """

    permission_classes = [
        IsOrganizationAdmin,
    ]

    http_method_names = [
        "get",
        "post",
        "put",
        "patch",
        "head",
        "options",
    ]

    def get_queryset(self):
        queryset = (
            Membership.objects
            .select_related(
                "user",
                "organization",
            )
            .prefetch_related(
                "roles",
                "branches",
            )
        )

        user = self.request.user

        if user.is_superuser:
            return queryset

        return (
            queryset
            .filter(
                Q(
                    organization__memberships__user=user,
                    organization__memberships__is_active=True,
                    organization__memberships__roles__code="ADMIN",
                    organization__memberships__roles__is_active=True,
                )
            )
            .distinct()
        )

    def get_serializer_class(self):
        if self.action in {
            "create",
            "update",
            "partial_update",
        }:
            return MembershipWriteSerializer

        return MembershipReadSerializer

    def perform_create(
        self,
        serializer,
    ):
        organization = (
            serializer.validated_data[
                "organization"
            ]
        )

        if not user_is_organization_admin(
            user=self.request.user,
            organization=organization,
        ):
            raise PermissionDenied(
                "No tiene permisos para crear "
                "membresías en esta organización."
            )

        serializer.save()


class MyOrganizationsView(APIView):
    """
    Devuelve el contexto organizacional
    del usuario autenticado.
    """

    permission_classes = [
        permissions.IsAuthenticated,
    ]

    def get(
        self,
        request,
    ):
        if request.user.is_superuser:
            data = self._get_superuser_data()

        else:
            data = self._get_user_data(
                request.user
            )

        serializer = MyOrganizationSerializer(
            data,
            many=True,
        )

        return Response(
            serializer.data,
            status=status.HTTP_200_OK,
        )

    def _get_user_data(
        self,
        user,
    ):
        memberships = (
            get_user_active_memberships(
                user
            )
        )

        data = []

        for membership in memberships:
            organization = (
                membership.organization
            )

            roles = (
                membership.roles
                .filter(
                    is_active=True
                )
                .order_by("name")
            )

            branches = (
                get_membership_accessible_branches(
                    membership
                )
            )

            data.append(
                {
                    "membership_id": (
                        membership.id
                    ),
                    "id": organization.id,
                    "name": organization.name,
                    "legal_name": (
                        organization.legal_name
                    ),
                    "tax_id": (
                        organization.tax_id
                    ),
                    "email": (
                        organization.email
                    ),
                    "phone": (
                        organization.phone
                    ),
                    "roles": [
                        {
                            "code": role.code,
                            "name": role.name,
                        }
                        for role in roles
                    ],
                    "all_branches_access": (
                        membership
                        .all_branches_access
                    ),
                    "branches": [
                        {
                            "id": branch.id,
                            "name": branch.name,
                            "code": branch.code,
                            "address": (
                                branch.address
                            ),
                            "commune": (
                                branch.commune
                            ),
                            "region": (
                                branch.region
                            ),
                        }
                        for branch in branches
                    ],
                }
            )

        return data

    def _get_superuser_data(self):
        organizations = (
            Organization.objects
            .filter(
                is_active=True
            )
            .prefetch_related(
                "branches"
            )
            .order_by("name")
        )

        data = []

        for organization in organizations:
            branches = (
                organization.branches
                .filter(
                    is_active=True
                )
                .order_by("name")
            )

            data.append(
                {
                    "membership_id": None,
                    "id": organization.id,
                    "name": organization.name,
                    "legal_name": (
                        organization.legal_name
                    ),
                    "tax_id": (
                        organization.tax_id
                    ),
                    "email": (
                        organization.email
                    ),
                    "phone": (
                        organization.phone
                    ),
                    "roles": [
                        {
                            "code": "SUPERUSER",
                            "name": (
                                "Administrador global"
                            ),
                        }
                    ],
                    "all_branches_access": True,
                    "branches": [
                        {
                            "id": branch.id,
                            "name": branch.name,
                            "code": branch.code,
                            "address": (
                                branch.address
                            ),
                            "commune": (
                                branch.commune
                            ),
                            "region": (
                                branch.region
                            ),
                        }
                        for branch in branches
                    ],
                }
            )

        return data