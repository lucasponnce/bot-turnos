class FakeQuery:
    # guarda la tabla y los datos que vamos a simular
    def __init__(self, tabla, datos):
        self.tabla = tabla
        self.datos = datos

        # guardamos los filtros que se aplicarán al ejecutar la consulta
        self.filtros = []

    # estos métodos simulan las consultas de Supabase, pero no aplican filtros
    def select(self, *args):
        return self

    def eq(self, columna, valor):
        # guardamos la condición para aplicarla cuando se ejecute la consulta
        self.filtros.append(("eq", columna, valor))
        return self

    def lt(self, columna, valor):
        # guardamos la condición para aplicarla cuando se ejecute la consulta
        self.filtros.append(("lt", columna, valor))
        return self

    def gt(self, columna, valor):
        # guardamos la condición para aplicarla cuando se ejecute la consulta
        self.filtros.append(("gt", columna, valor))
        return self

    def gte(self, columna, valor):
        # guardamos la condición para aplicarla cuando se ejecute la consulta
        self.filtros.append(("gte", columna, valor))
        return self

    def order(self, *args):
        return self

    # simula la ejecución de la consulta y devuelve los datos simulados
    def execute(self):
        # empezamos con todos los registros de la tabla
        resultados = self.datos.copy()

        # recorremos las condiciones que se agregaron a la consulta
        for operador, columna, valor in self.filtros:
            # conservamos solo los registros que coinciden con el valor buscado
            if operador == "eq":
                # creamos una lista vacía para guardar los registros que coincidan
                filtrados = []

                # recorremos todos los registros
                for registro in resultados:
                    # si el valor de la columna coincide, conservamos el registro
                    if registro[columna] == valor:
                        filtrados.append(registro)

                # actualizamos los resultados con los registros filtrados
                resultados = filtrados

            elif operador == "lt":
                # creamos una lista vacía para guardar los registros que coincidan
                filtrados = []

                # recorremos todos los registros
                for registro in resultados:
                    # si el valor de la columna es menor, conservamos el registro
                    if registro[columna] < valor:
                        filtrados.append(registro)

                resultados = filtrados

            elif operador == "gt":
                # creamos una lista vacía para guardar los registros que coincidan
                filtrados = []
            
                # recorremos todos los registros
                for registro in resultados:
                    # si el valor de la columna es mayor, conservamos el registro
                    if registro[columna] > valor:
                        filtrados.append(registro)
            
                resultados = filtrados

            elif operador == "gte":
                # creamos una lista vacía para guardar los registros que coincidan
                filtrados = []
                        
                # recorremos todos los registros
                for registro in resultados:
                    # si el valor de la columna es mayor o igual, conservamos el registro
                    if registro[columna] >= valor:
                        filtrados.append(registro)
                        
                resultados = filtrados            

        # devolvemos los registros después de aplicar todos los filtros
        return type("Response", (), {"data": resultados})()

class FakeSupabase:
    # recibe y guarda los datos falsos que usaremos en las pruebas
    def __init__(self, datos):
        self.datos = datos

    # busca la tabla solicitada y crea una consulta con sus datos
    # si la tabla no existe, devuelve una lista vacía
    def table(self, nombre):
        return FakeQuery(nombre, self.datos.get(nombre, []))

# datos que simulan los registros de nuestra base de datos
DATOS_PRUEBA = {
    # no hay bloqueos
    "bloqueo_horario": [],

    # el servicio dura media hora
    "servicio": [{"nombre": "Corte de pelo", "duracion_minutos": 30, "activo": True}],

    # el horario de atención es de 9 a 10 y está abierto
    "horario_atencion": [{"dia_semana": 1, "hora_apertura": "09:00:00", "hora_cierre": "10:00:00", "esta_abierto": True}],

    # no hay turnos reservados
    "turno": []
}

def test_disponibilidad_ofrece_horarios_cada_15_minutos(monkeypatch):
    # importamos el módulo donde la función
    from app.db import services

    # creamos una instancia falsa de Supabase con los datos de prueba
    supabase_falso = FakeSupabase(DATOS_PRUEBA)

    # reemplazamos temporalmente Supabase real por nuestro simulador
    monkeypatch.setattr(services, "supabase", supabase_falso)

    # ejecutamos la función que queremos probar
    resultado = services.consultar_disponibilidad("Corte de pelo", "2026-12-28")

    # comprobamos que los horarios sean exactamente los esperados
    assert resultado == {
        "abierto": True,
        "horarios": ["09:00", "09:15", "09:30"]
    }

def test_disponibilidad_respeta_turnos_existentes(monkeypatch):
    from app.db import services

    # copiamos los datos originales para no modificarlos
    datos = DATOS_PRUEBA.copy()

    # simulamos un turno que ocupa de 9:00 a 9:30
    datos["turno"] = [{"fecha_hora_inicio": "2026-12-28T09:00:00", "fecha_hora_fin": "2026-12-28T09:30:00", "estado": "CONFIRMADO"}]

    # reemplazamos supabase real por nuestro simulador
    monkeypatch.setattr(services, "supabase", FakeSupabase(datos))

    # consultamos la disponibilidad
    resultado = services.consultar_disponibilidad("Corte de pelo", "2026-12-28")

    # los únicos horarios disponibles deben ser las 9:30
    assert resultado == {
        "abierto": True,
        "horarios": ["09:30"]
    }

def test_disponibilidad_permite_turnos_pegados(monkeypatch):
    from app.db import services

    # copiamos los datos originales para no modificarlos
    datos = DATOS_PRUEBA.copy()

    # simulamos un turno que termina a las 9:30
    datos["turno"] = [{"fecha_hora_inicio": "2026-12-28T09:00:00", "fecha_hora_fin": "2026-12-28T09:30:00", "estado": "CONFIRMADO"}]

    # reemplazamos supabase real por nuestro simulador
    monkeypatch.setattr(services, "supabase", FakeSupabase(datos))

    # consultamos la disponibilidad
    resultado = services.consultar_disponibilidad("Corte de pelo", "2026-12-28")

    # el turno de las 9:30 debe estar disponible
    assert resultado == {
        "abierto": True,
        "horarios": ["09:30"]
    }

def test_disponibilidad_no_ofrece_horarios_dia_bloqueado(monkeypatch):
    from app.db import services

    # copiamos los datos originales y agregamos un bloqueo para ese día
    datos = DATOS_PRUEBA.copy()
    datos["bloqueo_horario"] = [{"motivo": "Feriado", "fecha_hora_inicio": "2026-12-28T00:00:00", "fecha_hora_fin": "2026-12-29T00:00:00"}]

    # reemplazamos supabase real por nuestro simulador
    monkeypatch.setattr(services, "supabase", FakeSupabase(datos))

    # consultamos la disponibilidad del día bloqueado
    resultado = services.consultar_disponibilidad("Corte de pelo", "2026-12-28")

    # comprobamos que el día esté cerrado y no tenga horarios disponibles (lista vacía)
    assert resultado == {
        "abierto": False,
        "motivo": "Feriado",
        "horarios": []
    }

def test_disponibilidad_ignora_bloqueos_de_otro_dia(monkeypatch):
    from app.db import services

    # copiamos los datos originales y agregamos un bloqueo para el 29 de diciembre
    datos = DATOS_PRUEBA.copy()
    datos["bloqueo_horario"] = [{"motivo": "Feriado", "fecha_hora_inicio": "2026-12-29T00:00:00", "fecha_hora_fin": "2026-12-30T00:00:00"}]

    # reemplazamos supabase real por nuestro simulador
    monkeypatch.setattr(services, "supabase", FakeSupabase(datos))

    # consultamos disponibilidad para el 28 de diciembre
    resultado = services.consultar_disponibilidad("Corte de pelo", "2026-12-28")

    # comprobamos que el negocio esté abierto y que se ofrezcan los horarios esperados
    assert resultado == {
        "abierto": True,
        "horarios": ["09:00", "09:15", "09:30"]
    }