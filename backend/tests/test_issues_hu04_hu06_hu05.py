import pytest
from django.core.management import call_command
from django.db import DatabaseError
from rest_framework.test import APIClient
from core.models import BitacoraCambio, RegistroDiaSimulado
from asistencia.models import Dispositivo, Estado

@pytest.mark.django_db
def test_api_lista_trabajadores_por_empresa(trabajador, trabajador_otra_empresa):
    r=APIClient().get('/api/asistencia/trabajadores/',HTTP_X_EMPRESA_ID='1',HTTP_X_PERFIL='RRHH')
    assert r.status_code==200
    assert [x['id'] for x in r.data]==[trabajador.id]
    assert r.data[0]['nombre_completo']==trabajador.apellidos_nombres

@pytest.mark.django_db
def test_api_administra_dispositivos_y_baja_logica(dispositivo_web):
    c=APIClient()
    c.credentials(HTTP_X_EMPRESA_ID='1',HTTP_X_PERFIL='RRHH')
    creado=c.post('/api/asistencia/dispositivos/',{'empresa_id':1,'establecimiento_id':1,'tipo_dispositivo':'WEB','codigo':'WEB-02','nombre':'Portal alterno'},format='json')
    assert creado.status_code==201
    r=c.get('/api/asistencia/dispositivos/'); assert r.status_code==200
    r=c.patch(f'/api/asistencia/dispositivos/{dispositivo_web.id}/',{'nombre':'Portal actualizado'},format='json',HTTP_X_EMPRESA_ID='1')
    assert r.status_code==200 and r.data['nombre']=='Portal actualizado'
    r=c.delete(f'/api/asistencia/dispositivos/{dispositivo_web.id}/',HTTP_X_EMPRESA_ID='1')
    assert r.status_code==204
    dispositivo_web.refresh_from_db(); assert dispositivo_web.estado==Estado.INACTIVO

@pytest.mark.django_db
def test_bitacora_solo_lectura_y_append_only():
    b=BitacoraCambio.objects.create(empresa_id=1,entidad='turno',entidad_id='1',accion='CREAR',actor='test')
    r=APIClient().get('/api/asistencia/bitacora-cambios/',HTTP_X_EMPRESA_ID='1',HTTP_X_PERFIL='RRHH')
    assert r.status_code==200 and r.data[0]['id']==b.id
    with pytest.raises(DatabaseError):
        BitacoraCambio.objects.filter(pk=b.pk).update(accion='ALTERAR')

@pytest.mark.django_db
def test_comando_carga_mes_simulado_desde_catalogos_vacios():
    call_command('cargar_mes_simulado',empresa=1,anio=2026,mes=11,verbosity=0)
    assert RegistroDiaSimulado.objects.filter(empresa_id=1).count()==60
    assert RegistroDiaSimulado.objects.filter(estado='FAL').exists()
    assert RegistroDiaSimulado.objects.filter(estado='FER').exists()
    assert RegistroDiaSimulado.objects.filter(turno_nombre='Nocturno').exists()
    assert RegistroDiaSimulado.objects.filter(estado='TAR').exists()

@pytest.mark.django_db
def test_seed_simulado_incluye_rol_jefe_y_centro_costo():
    call_command('cargar_datos_prueba', empresa=1, verbosity=0)
    from core.models import Trabajador
    jefe=Trabajador.objects.get(empresa_id=1,codigo='T0001')
    subordinado=Trabajador.objects.get(empresa_id=1,codigo='T0002')
    assert jefe.rol=='JEFE'
    assert subordinado.rol=='TRABAJADOR'
    assert subordinado.jefe_directo_id==jefe.id
    assert subordinado.centro_costo_id is not None

@pytest.mark.django_db
def test_bitacora_no_admite_escritura_por_api():
    r=APIClient().post('/api/asistencia/bitacora-cambios/', {'empresa_id':1}, format='json', HTTP_X_EMPRESA_ID='1')
    assert r.status_code==405

@pytest.mark.django_db
def test_dispositivos_requieren_perfil_rrhh(dispositivo_web):
    r=APIClient().get('/api/asistencia/dispositivos/',HTTP_X_EMPRESA_ID='1')
    assert r.status_code==403
