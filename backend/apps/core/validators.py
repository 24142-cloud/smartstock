"""Field validators shared by several apps."""

from django.core.validators import RegexValidator

PHONE_VALIDATOR = RegexValidator(
    r"^\+222\d{8}$", "Saisissez un numéro au format +222 suivi de 8 chiffres."
)
