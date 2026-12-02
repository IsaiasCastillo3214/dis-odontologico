import re

from django.core.exceptions import ValidationError


def normalize_chilean_rut(value: str) -> str:
    """
    Normaliza un RUT chileno.

    Ejemplos:

    12.345.678-5 -> 12345678-5
    12345678-5   -> 12345678-5
    123456785    -> 12345678-5
    """

    if value is None:
        return ""

    rut = str(value).strip().upper()

    rut = rut.replace(".", "")
    rut = rut.replace(" ", "")
    rut = rut.replace("-", "")

    if len(rut) < 2:
        return rut

    body = rut[:-1]
    verifier = rut[-1]

    return f"{body}-{verifier}"


def calculate_chilean_rut_verifier(
    body: str,
) -> str:
    """
    Calcula el dígito verificador de un RUT chileno.
    """

    total = 0
    multiplier = 2

    for digit in reversed(body):
        total += int(digit) * multiplier

        multiplier += 1

        if multiplier > 7:
            multiplier = 2

    result = 11 - (total % 11)

    if result == 11:
        return "0"

    if result == 10:
        return "K"

    return str(result)


def validate_chilean_rut(value: str) -> None:
    """
    Valida estructura y dígito verificador de un RUT chileno.
    """

    rut = normalize_chilean_rut(value)

    match = re.fullmatch(
        r"(\d{1,8})-([\dK])",
        rut,
    )

    if not match:
        raise ValidationError(
            "Ingrese un RUT chileno válido."
        )

    body = match.group(1)
    verifier = match.group(2)

    expected_verifier = (
        calculate_chilean_rut_verifier(body)
    )

    if verifier != expected_verifier:
        raise ValidationError(
            "El dígito verificador del RUT no es válido."
        )