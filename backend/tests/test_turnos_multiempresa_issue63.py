import pytest
from rest_framework.test import APIClient
from asistencia.models import Turno

@pytest.mark.django_db
def test_detalle_turno_de_otra_empresa_se_rechaza():
    turno=Turno.objects.create(empresa_id=2,nombre='Privado',hora_entrada='08:00',hora_salida='17:00',creado_por='test')
    r=APIClient().get(f'/api/asistencia/turnos/{turno.id}/',HTTP_X_EMPRESA_ID='1')
    assert r.status_code==404
    assert APIClient().patch(f'/api/asistencia/turnos/{turno.id}/', {'nombre':'Intruso'}, format='json', HTTP_X_EMPRESA_ID='1').status_code==404
    assert APIClient().delete(f'/api/asistencia/turnos/{turno.id}/', HTTP_X_EMPRESA_ID='1').status_code==404

@pytest.mark.django_db
def test_listado_turnos_solo_empresa_de_sesion():
    Turno.objects.create(empresa_id=1,nombre='Propio',hora_entrada='08:00',hora_salida='17:00',creado_por='test')
    Turno.objects.create(empresa_id=2,nombre='Ajeno',hora_entrada='08:00',hora_salida='17:00',creado_por='test')
    r=APIClient().get('/api/asistencia/turnos/',HTTP_X_EMPRESA_ID='1')
    assert r.status_code==200 and all(x['empresa_id']==1 for x in r.data)

@pytest.mark.django_db
def test_sin_empresa_de_sesion_no_se_exponen_turnos():
    Turno.objects.create(empresa_id=1,nombre='Privado',hora_entrada='08:00',hora_salida='17:00',creado_por='test')
    r=APIClient().get('/api/asistencia/turnos/')
    assert r.status_code==200 and r.data==[]
