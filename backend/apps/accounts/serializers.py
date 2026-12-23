"""Serializers of the auth and user endpoints (``docs/api/endpoints.md`` § 2 and § 3)."""

from __future__ import annotations

from typing import Any, ClassVar

from django.contrib.auth import password_validation
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import RegexValidator
from rest_framework import serializers

from apps.accounts.models import Role, User

PHONE_VALIDATOR = RegexValidator(
    r"^\+222\d{8}$", "Saisissez un numéro au format +222 suivi de 8 chiffres."
)

READ_ONLY_ME_FIELDS = ("email", "role", "is_active")


class UserMeSerializer(serializers.ModelSerializer):
    """Utilisateur connecté (``UserMe``)."""

    full_name = serializers.CharField(read_only=True)
    role_display = serializers.CharField(source="get_role_display", read_only=True)

    class Meta:
        model = User
        fields: ClassVar[list[str]] = [
            "id",
            "email",
            "first_name",
            "last_name",
            "full_name",
            "phone",
            "role",
            "role_display",
            "last_login",
        ]
        read_only_fields = fields


class UserSerializer(UserMeSerializer):
    """Utilisateur vu par un administrateur : ``UserMe`` + statut et date de création."""

    class Meta(UserMeSerializer.Meta):
        fields: ClassVar[list[str]] = [*UserMeSerializer.Meta.fields, "is_active", "date_joined"]
        read_only_fields = fields


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(trim_whitespace=False, style={"input_type": "password"})


class TokenPairSerializer(serializers.Serializer):
    access = serializers.CharField()
    refresh = serializers.CharField()


class LoginResponseSerializer(TokenPairSerializer):
    user = UserMeSerializer()


class RefreshSerializer(serializers.Serializer):
    refresh = serializers.CharField()


class MeUpdateSerializer(serializers.Serializer):
    """Prénom, nom et téléphone ; l'email, le rôle et le statut sont refusés (400)."""

    first_name = serializers.CharField(max_length=150, required=False, allow_blank=False)
    last_name = serializers.CharField(max_length=150, required=False, allow_blank=False)
    phone = serializers.CharField(
        max_length=20, required=False, allow_blank=True, validators=[PHONE_VALIDATOR]
    )

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        sent = set(self.initial_data) if isinstance(self.initial_data, dict) else set()
        refused = {
            field: ["Ce champ ne peut pas être modifié depuis votre compte."]
            for field in READ_ONLY_ME_FIELDS
            if field in sent
        }
        if refused:
            raise serializers.ValidationError(refused)
        return attrs


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(trim_whitespace=False)
    new_password = serializers.CharField(trim_whitespace=False)

    def validate_current_password(self, value: str) -> str:
        user: User = self.context["request"].user
        if not user.check_password(value):
            raise serializers.ValidationError("Le mot de passe actuel est incorrect.")
        return value

    def validate_new_password(self, value: str) -> str:
        password_validation.validate_password(value, self.context["request"].user)
        return value


class UserCreateSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)
    first_name = serializers.CharField(max_length=150)
    last_name = serializers.CharField(max_length=150)
    phone = serializers.CharField(
        max_length=20, required=False, allow_blank=True, default="", validators=[PHONE_VALIDATOR]
    )
    role = serializers.ChoiceField(choices=Role.choices)
    password = serializers.CharField(trim_whitespace=False, write_only=True)

    def validate_email(self, value: str) -> str:
        email = value.strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise serializers.ValidationError("Un compte utilise déjà cette adresse email.")
        return email

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        candidate = User(
            email=attrs["email"], first_name=attrs["first_name"], last_name=attrs["last_name"]
        )
        try:
            password_validation.validate_password(attrs["password"], candidate)
        except DjangoValidationError as error:
            raise serializers.ValidationError({"password": list(error.messages)}) from error
        return attrs


class UserUpdateSerializer(serializers.Serializer):
    first_name = serializers.CharField(max_length=150, required=False)
    last_name = serializers.CharField(max_length=150, required=False)
    phone = serializers.CharField(
        max_length=20, required=False, allow_blank=True, validators=[PHONE_VALIDATOR]
    )
    role = serializers.ChoiceField(choices=Role.choices, required=False)
    is_active = serializers.BooleanField(required=False)


class SetPasswordSerializer(serializers.Serializer):
    new_password = serializers.CharField(trim_whitespace=False)

    def validate_new_password(self, value: str) -> str:
        password_validation.validate_password(value, self.context.get("user"))
        return value
