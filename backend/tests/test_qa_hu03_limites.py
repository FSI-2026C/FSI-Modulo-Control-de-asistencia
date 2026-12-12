"""Pruebas de QA de HU-03 (issue #25): fechas en el límite del calendario.

CA-03: una fecha inválida debe responder 400 con el campo y el motivo.
"""
import pytest
from rest_framework.test import APIClient

pytestmark = pytest.mark.django_db

URL = "/api/asistencia/marcaciones/"


@pytest.fixture
def api():
    return APIClient()


def _consultar(api, trabajador, desde, hasta):
    return api.get(
        URL,
        {"trabajador_id": trabajador.pk, "desde": desde, "hasta": hasta},
        HTTP_X_TRABAJADOR=str(trabajador.pk),
    )


def test_ca03_ultimo_dia_representable_sigue_respondiendo_200(api, trabajador):
    assert _consultar(api, trabajador, "2026-11-01", "9999-12-30").status_code == 200


@pytest.mark.xfail(
    raises=OverflowError,
    strict=True,
    reason="BUG-03-1: hasta=9999-12-31 provoca OverflowError (500) en services/consulta.py:rango_utc; "
    "debería responder 400. Quitar el xfail cuando se corrija.",
)
def test_ca03_hasta_9999_12_31_responde_400_y_no_500(api, trabajador):
    api.raise_request_exception = True
    respuesta = _consultar(api, trabajador, "2026-11-01", "9999-12-31")
    assert respuesta.status_code == 400
    assert "hasta" in respuesta.json()
