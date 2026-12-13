"""Fixtures compartidas por las pruebas de HU-02 y HU-03.

Los catálogos (tipo_marcacion, tipo_dispositivo, …) los carga la migración
0002, así que aquí solo se crean trabajadores provisionales y dispositivos.
"""
from datetime import date

import pytest
from rest_framework.test import APIClient

from asistencia.models import Dispositivo, Estado, TipoDispositivo
from core.models import Trabajador

EMPRESA = 1


@pytest.fixture
def api():
    cliente = APIClient()
    cliente.credentials(HTTP_X_EMPRESA_ID="1")
    return cliente


def crear_trabajador(**extra) -> Trabajador:
    datos = {
        "empresa_id": EMPRESA,
        "codigo": "T0001",
        "tipo_documento": "1",
        "numero_documento": "12345678",
        "apellidos_nombres": "QUISPE MAMANI, ANA",
        "fecha_ingreso": date(2024, 1, 2),
    }
    datos.update(extra)
    return Trabajador.objects.create(**datos)


def crear_dispositivo(codigo: str, tipo: str, **extra) -> Dispositivo:
    datos = {
        "empresa_id": EMPRESA,
        "establecimiento_id": 1,
        "tipo_dispositivo": TipoDispositivo.objects.get(pk=tipo),
        "codigo": codigo,
        "nombre": f"Dispositivo {codigo}",
        "estado": Estado.ACTIVO,
        "creado_por": "seed",
    }
    datos.update(extra)
    return Dispositivo.objects.create(**datos)


@pytest.fixture
def trabajador(db):
    return crear_trabajador()


@pytest.fixture
def otro_trabajador(db):
    return crear_trabajador(codigo="T0002", numero_documento="87654321", apellidos_nombres="ROJAS PAZ, LUIS")


@pytest.fixture
def trabajador_otra_empresa(db):
    return crear_trabajador(
        empresa_id=2, codigo="T0003", numero_documento="11112222", apellidos_nombres="SOTO VERA, MARIA"
    )


@pytest.fixture
def dispositivo_web(db):
    return crear_dispositivo("WEB-01", TipoDispositivo.WEB)


@pytest.fixture
def dispositivo_movil(db):
    return crear_dispositivo("MOV-01", TipoDispositivo.MOVIL)


@pytest.fixture
def dispositivo_qr(db):
    return crear_dispositivo("QR-01", TipoDispositivo.QR)


@pytest.fixture
def dispositivo_inactivo(db):
    return crear_dispositivo("WEB-99", TipoDispositivo.WEB, estado=Estado.INACTIVO)
