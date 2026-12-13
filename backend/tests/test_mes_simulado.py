"""Issue #50 / HU-05 · Comando que carga un mes SIMULADO de marcaciones desde una base vacía."""
from datetime import date, datetime, timezone
from io import StringIO
from zoneinfo import ZoneInfo

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from rest_framework.test import APIClient

from asistencia.models import Dispositivo, Marcacion, Turno
from asistencia.simulados import generador, plan
from asistencia.simulados.carga import cargar_mes, interpretar_mes, resumen_por_trabajador
from core.models import Trabajador
from core.simulados.calendario import feriados_entre

pytestmark = pytest.mark.django_db
LIMA = ZoneInfo("America/Lima")
AHORA = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)


def _cargar(**extra):
    return cargar_mes(1, 2026, 10, ahora=AHORA, **extra)


def _lima(m: Marcacion) -> datetime:
    return m.fecha_hora.astimezone(LIMA)


def test_el_comando_carga_el_mes_desde_una_base_vacia_sin_errores():
    assert Marcacion.objects.count() == 0 and Trabajador.objects.count() == 0
    salida = StringIO()
    call_command("cargar_mes_simulado", stdout=salida)
    texto = salida.getvalue()
    assert "SIMULADO" in texto and "Mes simulado cargado" in texto
    assert Marcacion.objects.count() > 800
    assert Turno.objects.count() == 3
    assert Dispositivo.objects.count() == 3
    assert Trabajador.objects.count() == 10


def test_el_comando_es_idempotente():
    call_command("cargar_mes_simulado", stdout=StringIO())
    total = Marcacion.objects.count()
    salida = StringIO()
    call_command("cargar_mes_simulado", stdout=salida)
    assert Marcacion.objects.count() == total
    assert "ya estaba cargado" in salida.getvalue()


def test_un_mes_invalido_o_no_cerrado_responde_con_error():
    with pytest.raises(CommandError, match="AAAA-MM"):
        call_command("cargar_mes_simulado", "--mes", "octubre", stdout=StringIO())
    with pytest.raises(CommandError, match="no ha terminado"):
        call_command("cargar_mes_simulado", "--mes", "2999-01", stdout=StringIO())
    assert Marcacion.objects.count() == 0


def test_interpretar_mes():
    hoy = date(2026, 12, 12)
    assert interpretar_mes("2026-11", hoy) == (2026, 11)
    with pytest.raises(ValueError):
        interpretar_mes("2026-12", hoy)  # el mes actual aún no terminó
    with pytest.raises(ValueError):
        interpretar_mes("2026-13", hoy)


def test_el_mes_incluye_puntualidad_tardanzas_faltas_feriados_y_turnos_nocturnos():
    resultado = _cargar()
    assert resultado.conteo(generador.PUNTUAL) > 0
    assert resultado.conteo(generador.TARDANZA) == sum(t for _, t, _ in plan.PLAN_TRABAJADORES.values())
    assert resultado.conteo(generador.FALTA) == sum(f for _, _, f in plan.PLAN_TRABAJADORES.values())
    assert resultado.conteo(generador.FERIADO) == len(plan.PLAN_TRABAJADORES)  # 8 de octubre
    assert resultado.dias_nocturnos > 0


def test_los_feriados_y_las_faltas_no_tienen_marcaciones():
    resultado = _cargar()
    for dia in resultado.dias:
        if dia.estado not in (generador.FERIADO, generador.FALTA):
            continue
        marcas = [
            m for m in Marcacion.objects.filter(trabajador_id=dia.trabajador_id) if _lima(m).date() == dia.fecha
        ]
        if dia.nocturno:
            # Solo pueden aparecer el refrigerio y la salida (de madrugada) del turno que empezó la noche anterior.
            assert all(m.tipo_marcacion_id != "ENT" and _lima(m).hour < 8 for m in marcas), (dia, marcas)
        else:
            assert marcas == [], (dia, marcas)


def test_el_turno_nocturno_entra_de_noche_y_sale_despues_de_medianoche():
    _cargar()
    t5 = Trabajador.objects.get(codigo="T0005")
    marcas = list(Marcacion.objects.filter(trabajador_id=t5.pk).order_by("fecha_hora"))
    entradas = [m for m in marcas if m.tipo_marcacion_id == "ENT"]
    salidas = [m for m in marcas if m.tipo_marcacion_id == "SAL"]
    assert len(entradas) == len(salidas) > 0
    for entrada, salida in zip(entradas, salidas):
        assert _lima(entrada).hour >= 21
        assert _lima(salida).date() > _lima(entrada).date()
        assert _lima(salida).hour < 8


def test_puntual_y_tardanza_respetan_la_tolerancia_del_turno():
    _cargar()
    estados = {(d.trabajador_id, d.fecha): d for d in generador_dias()}
    for (trabajador_id, fecha), dia in estados.items():
        if dia.estado not in (generador.PUNTUAL, generador.TARDANZA):
            continue
        turno = plan.TURNOS[dia.turno]
        entrada = Marcacion.objects.filter(
            trabajador_id=trabajador_id, tipo_marcacion_id="ENT",
            fecha_hora__gte=datetime.combine(fecha, turno.hora_entrada, tzinfo=LIMA).replace(hour=max(turno.hora_entrada.hour - 1, 0)),
        ).order_by("fecha_hora").first()
        programada = datetime.combine(fecha, turno.hora_entrada, tzinfo=LIMA)
        segundos = (entrada.fecha_hora - programada).total_seconds()
        if dia.estado == generador.PUNTUAL:
            assert segundos <= turno.tolerancia_min * 60
        else:
            assert segundos > turno.tolerancia_min * 60
            assert dia.minutos_tardanza == int(segundos // 60)


def generador_dias():
    trabajadores = [
        generador.TrabajadorSim(t.pk, t.codigo, t.fecha_ingreso, t.fecha_cese) for t in Trabajador.objects.all()
    ]
    dias, _ = generador.generar_mes(
        trabajadores, 2026, 10, plan.SEMILLA_POR_DEFECTO, feriados_entre(date(2026, 10, 1), date(2026, 10, 31)), AHORA
    )
    return dias


def test_las_marcaciones_cumplen_las_reglas_de_la_tabla():
    _cargar()
    ingreso = {t.pk: t.fecha_ingreso for t in Trabajador.objects.all()}
    for m in Marcacion.objects.select_related("dispositivo"):
        assert m.es_manual == "N" and m.creado_por == plan.ACTOR and m.empresa_id == 1
        assert _lima(m).date() >= ingreso[m.trabajador_id]
        if m.dispositivo.tipo_dispositivo_id == "MOV":
            assert m.latitud is not None and m.longitud is not None
        else:
            assert m.latitud is None and m.longitud is None
        assert (m.ip_origen is not None) == (m.dispositivo.tipo_dispositivo_id == "WEB")


def test_la_misma_semilla_da_los_mismos_datos_y_otra_semilla_da_otros():
    trabajadores = [generador.TrabajadorSim(1, "T0001", date(2024, 1, 2))]
    feriados = feriados_entre(date(2026, 10, 1), date(2026, 10, 31))
    a = generador.generar_mes(trabajadores, 2026, 10, 1, feriados, AHORA)
    b = generador.generar_mes(trabajadores, 2026, 10, 1, feriados, AHORA)
    c = generador.generar_mes(trabajadores, 2026, 10, 2, feriados, AHORA)
    assert a == b
    assert a[1] != c[1]


def test_no_se_simulan_dias_anteriores_al_ingreso_ni_posteriores_al_cese():
    trabajadores = [generador.TrabajadorSim(1, "T0001", date(2026, 10, 15), date(2026, 10, 20))]
    dias, marcas = generador.generar_mes(trabajadores, 2026, 10, 1, {}, AHORA)
    assert dias and all(date(2026, 10, 15) <= d.fecha <= date(2026, 10, 20) for d in dias)
    assert all(date(2026, 10, 15) <= m.fecha_hora.astimezone(LIMA).date() <= date(2026, 10, 20) for m in marcas)


def test_un_dia_que_aun_no_termino_no_se_simula():
    trabajadores = [generador.TrabajadorSim(1, "T0001", date(2024, 1, 2))]
    ahora = datetime(2026, 10, 10, 9, 0, tzinfo=LIMA).astimezone(timezone.utc)
    _, marcas = generador.generar_mes(trabajadores, 2026, 10, 1, {}, ahora)
    assert marcas and max(m.fecha_hora for m in marcas) <= ahora


def test_resumen_por_trabajador_cuenta_los_escenarios():
    resultado = _cargar()
    tabla = resumen_por_trabajador(resultado.dias)
    assert tabla["T0010"][generador.FALTA] == 2 and tabla["T0010"][generador.TARDANZA] == 3
    assert tabla["T0005"]["NOC"] == tabla["T0005"][generador.PUNTUAL] + tabla["T0005"][generador.TARDANZA]


def test_las_marcaciones_cargadas_se_consultan_por_la_api():
    _cargar()
    t1 = Trabajador.objects.get(codigo="T0001")
    respuesta = APIClient().get(
        "/api/asistencia/marcaciones/",
        {"trabajador_id": t1.pk, "desde": "2026-10-01", "hasta": "2026-10-31"},
        HTTP_X_TRABAJADOR=str(t1.pk),
    )
    assert respuesta.status_code == 200
    assert respuesta.data["count"] == 19 * 4 + 2 * 4  # 21 días trabajados (puntuales y tardanzas) × 4 marcas
