"""Authentication (``auth/``) and user management (``users/``) endpoints.

Thin views: validate with a serializer, call a service, return a response.
"""

from __future__ import annotations

from typing import cast

from drf_spectacular.utils import OpenApiExample, OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts import selectors, services
from apps.accounts.filters import UserFilter
from apps.accounts.models import User
from apps.accounts.serializers import (
    ChangePasswordSerializer,
    LoginResponseSerializer,
    LoginSerializer,
    MeUpdateSerializer,
    RefreshSerializer,
    SetPasswordSerializer,
    TokenPairSerializer,
    UserCreateSerializer,
    UserMeSerializer,
    UserSerializer,
    UserUpdateSerializer,
)
from apps.accounts.throttles import (
    LoginEmailRateThrottle,
    LoginRateThrottle,
    PasswordChangeRateThrottle,
)
from apps.core.permissions import IsAdmin
from apps.core.serializers import ErrorSerializer

AUTH_TAG = ["Authentification"]
USERS_TAG = ["Utilisateurs"]

ERRORS_400 = OpenApiResponse(ErrorSerializer, description="Données invalides.")
ERRORS_401 = OpenApiResponse(ErrorSerializer, description="Non authentifié.")
ERRORS_429 = OpenApiResponse(ErrorSerializer, description="Trop de tentatives.")
ERRORS_403 = OpenApiResponse(ErrorSerializer, description="Réservé aux administrateurs.")
ERRORS_404 = OpenApiResponse(ErrorSerializer, description="Utilisateur introuvable.")
ERRORS_409 = OpenApiResponse(
    ErrorSerializer, description="Dernier administrateur actif, ou son propre compte."
)


def _user(request: Request) -> User:
    return cast(User, request.user)


class PublicAuthView(APIView):
    """Base of the public ``auth/`` views: no authenticator, yet a failure stays a 401.

    DRF turns ``AuthenticationFailed`` into 403 when a view has no authenticator to name in
    ``WWW-Authenticate``; these endpoints answer 401 with the Bearer scheme instead.
    """

    authentication_classes = []
    permission_classes = [AllowAny]

    def get_authenticate_header(self, request: Request) -> str:
        return 'Bearer realm="api"'


class LoginView(PublicAuthView):
    throttle_classes = [LoginRateThrottle, LoginEmailRateThrottle]

    @extend_schema(
        operation_id="auth_login",
        summary="Se connecter",
        description=(
            "Vérifie l'email et le mot de passe et renvoie une paire de jetons JWT. "
            "Limité à 5 tentatives par minute et par adresse IP, et à 10 par minute et par "
            "compte. "
            "Les connexions réussies et échouées sont journalisées."
        ),
        tags=AUTH_TAG,
        request=LoginSerializer,
        responses={
            200: LoginResponseSerializer,
            400: ERRORS_400,
            401: OpenApiResponse(ErrorSerializer, description="Email ou mot de passe incorrect."),
            429: ERRORS_429,
        },
        examples=[
            OpenApiExample(
                "Connexion",
                value={"email": "admin@smartstock.mr", "password": "••••••••••"},
                request_only=True,
            )
        ],
    )
    def post(self, request: Request) -> Response:
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user, tokens = services.login(request=request, **serializer.validated_data)
        return Response(
            {
                "access": tokens.access,
                "refresh": tokens.refresh,
                "user": UserMeSerializer(user).data,
            }
        )


class RefreshView(PublicAuthView):
    @extend_schema(
        operation_id="auth_refresh",
        summary="Renouveler les jetons",
        description="Rotation : l'ancien jeton de rafraîchissement est mis en liste noire.",
        tags=AUTH_TAG,
        request=RefreshSerializer,
        responses={200: TokenPairSerializer, 400: ERRORS_400, 401: ERRORS_401},
    )
    def post(self, request: Request) -> Response:
        serializer = RefreshSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        tokens = services.refresh_tokens(serializer.validated_data["refresh"])
        return Response({"access": tokens.access, "refresh": tokens.refresh})


class LogoutView(APIView):
    @extend_schema(
        operation_id="auth_logout",
        summary="Se déconnecter",
        description="Met le jeton de rafraîchissement de la session en liste noire.",
        tags=AUTH_TAG,
        request=RefreshSerializer,
        responses={204: None, 400: ERRORS_400, 401: ERRORS_401},
    )
    def post(self, request: Request) -> Response:
        serializer = RefreshSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.logout(
            user=_user(request), raw_refresh=serializer.validated_data["refresh"], request=request
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    @extend_schema(
        operation_id="auth_me_retrieve",
        summary="Mon compte",
        description="L'utilisateur connecté.",
        tags=AUTH_TAG,
        responses={200: UserMeSerializer, 401: ERRORS_401},
    )
    def get(self, request: Request) -> Response:
        return Response(UserMeSerializer(_user(request)).data)

    @extend_schema(
        operation_id="auth_me_partial_update",
        summary="Modifier mon profil",
        description="Prénom, nom et téléphone. L'email, le rôle et le statut sont refusés (400).",
        tags=AUTH_TAG,
        request=MeUpdateSerializer,
        responses={200: UserMeSerializer, 400: ERRORS_400, 401: ERRORS_401},
    )
    def patch(self, request: Request) -> Response:
        serializer = MeUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        user = services.update_profile(
            user=_user(request), data=dict(serializer.validated_data), request=request
        )
        return Response(UserMeSerializer(user).data)


class ChangePasswordView(APIView):
    throttle_classes = [PasswordChangeRateThrottle]

    @extend_schema(
        operation_id="auth_change_password",
        summary="Changer mon mot de passe",
        description=(
            "Vérifie le mot de passe actuel et applique les règles de mot de passe. "
            "Toutes les sessions de l'utilisateur sont fermées ; le BFF reconnecte la session "
            "courante."
        ),
        tags=AUTH_TAG,
        request=ChangePasswordSerializer,
        responses={204: None, 400: ERRORS_400, 401: ERRORS_401, 429: ERRORS_429},
    )
    def post(self, request: Request) -> Response:
        serializer = ChangePasswordSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        services.change_password(
            user=_user(request),
            new_password=serializer.validated_data["new_password"],
            request=request,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema_view(
    list=extend_schema(
        operation_id="users_list",
        summary="Lister les utilisateurs",
        description=(
            "Comptes actifs et désactivés, réservés aux administrateurs. Filtres `role` et "
            "`is_active`, recherche sur l'email, le prénom et le nom."
        ),
        tags=USERS_TAG,
        responses={200: UserSerializer, 401: ERRORS_401, 403: ERRORS_403},
    ),
    retrieve=extend_schema(
        operation_id="users_retrieve",
        summary="Détail d'un utilisateur",
        description="Réservé aux administrateurs.",
        tags=USERS_TAG,
        responses={200: UserSerializer, 401: ERRORS_401, 403: ERRORS_403, 404: ERRORS_404},
    ),
)
class UserViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    """Accounts, for administrators only. « Supprimer » = désactiver; ``PUT`` → 405."""

    permission_classes = [IsAdmin]
    serializer_class = UserSerializer
    filterset_class = UserFilter
    search_fields = ["email", "first_name", "last_name"]
    ordering_fields = ["last_name", "email", "date_joined", "last_login"]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):  # pyright: ignore[reportIncompatibleMethodOverride]
        return selectors.user_list()

    @extend_schema(
        operation_id="users_create",
        summary="Créer un utilisateur",
        description="L'email doit être libre ; le mot de passe suit les règles de sécurité.",
        tags=USERS_TAG,
        request=UserCreateSerializer,
        responses={201: UserSerializer, 400: ERRORS_400, 401: ERRORS_401, 403: ERRORS_403},
    )
    def create(self, request: Request) -> Response:
        serializer = UserCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = services.create_user(
            actor=_user(request), data=dict(serializer.validated_data), request=request
        )
        return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)

    @extend_schema(
        operation_id="users_partial_update",
        summary="Modifier un utilisateur",
        description=(
            "Profil, rôle et statut. 409 pour retirer le rôle Administrateur au dernier "
            "administrateur actif, le désactiver, ou modifier son propre rôle ou statut."
        ),
        tags=USERS_TAG,
        request=UserUpdateSerializer,
        responses={
            200: UserSerializer,
            400: ERRORS_400,
            401: ERRORS_401,
            403: ERRORS_403,
            404: ERRORS_404,
            409: ERRORS_409,
        },
    )
    def partial_update(self, request: Request, pk: str | None = None) -> Response:
        user = self.get_object()
        serializer = UserUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        user = services.update_user(
            actor=_user(request),
            user=user,
            data=dict(serializer.validated_data),
            request=request,
        )
        return Response(UserSerializer(user).data)

    @extend_schema(
        operation_id="users_destroy",
        summary="Désactiver un utilisateur",
        description=(
            "Le compte n'est jamais supprimé (il reste dans l'historique) : il est désactivé "
            "et ses sessions sont fermées."
        ),
        tags=USERS_TAG,
        responses={204: None, 401: ERRORS_401, 403: ERRORS_403, 404: ERRORS_404, 409: ERRORS_409},
    )
    def destroy(self, request: Request, pk: str | None = None) -> Response:
        services.deactivate_user(actor=_user(request), user=self.get_object(), request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(
        operation_id="users_set_password",
        summary="Définir le mot de passe d'un utilisateur",
        description=(
            "Réinitialisation par un administrateur (mot de passe oublié). "
            "Les sessions de l'utilisateur sont fermées."
        ),
        tags=USERS_TAG,
        request=SetPasswordSerializer,
        responses={204: None, 400: ERRORS_400, 401: ERRORS_401, 403: ERRORS_403, 404: ERRORS_404},
    )
    @action(detail=True, methods=["post"], url_path="set-password")
    def set_password(self, request: Request, pk: str | None = None) -> Response:
        user = self.get_object()
        serializer = SetPasswordSerializer(data=request.data, context={"user": user})
        serializer.is_valid(raise_exception=True)
        services.set_password(
            actor=_user(request),
            user=user,
            new_password=serializer.validated_data["new_password"],
            request=request,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)
