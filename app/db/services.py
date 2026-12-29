from datetime import datetime, timedelta, timezone
from typing import Optional
from app.db.client import supabase

VENTANA_HORAS = 24

def obtener_servicios_texto() -> str:
    # traemos solo los servicios activos para mostrarlos
    response = (
        supabase.table("servicio")
        .select("id, nombre, duracion_minutos, precio")
        .eq("activo", True)
        .execute()
    )

    servicios = response.data
    if not servicios:
        return "Actualmente no tenemos servicios disponibles."

    # armamos la lista numerada para mandar por WhatsApp
    mensaje = "*Nuestros servicios disponibles son:*\n\n"
    for i, servicio in enumerate(servicios, 1):
        mensaje += f"*{i}. {servicio['nombre']}*\n"
        mensaje += f"Duración: {servicio['duracion_minutos']} minutos\n"
        mensaje += f"Precio: ${servicio['precio']}\n\n"

    # mostramos al cliente cómo elegir un servicio
    mensaje += "Escribí el *nombre* o *número* del servicio que querés reservar."
    return mensaje


def obtener_historial(telefono_cliente: str) -> list:
    # buscamos el registro de conversación del cliente en Supabase
    response = (
        supabase.table("conversacion")
        .select("historial, ultima_actividad")
        .eq("telefono_cliente", telefono_cliente)
        .execute()
    )

    filas = response.data
    if not filas:
        # si nunca habló o no hay nada guardado, arrancamos con el historial vacío
        return []

    fila = filas[0]
    ultima_actividad = datetime.fromisoformat(fila["ultima_actividad"])

    # si pasó más de 24 horas, ignoramos el contexto viejo y arrancamos de cero
    if datetime.now(timezone.utc) - ultima_actividad > timedelta(hours=VENTANA_HORAS):
        return []

    return fila["historial"]


def guardar_historial(telefono_cliente: str, historial: list):
    # guardamos el historial usando el número del cliente para no duplicar chats
    return (
        supabase.table("conversacion")
        .upsert({
            "telefono_cliente": telefono_cliente,
            "historial": historial,
            "ultima_actividad": datetime.now(timezone.utc).isoformat(),
        })
        .execute()
    )


def obtener_horarios_texto() -> str:
    # pedimos solo los días abiertos ordenados por día de la semana
    response = (
        supabase.table("horario_atencion")
        .select("dia_semana, hora_apertura, hora_cierre, esta_abierto")
        .eq("esta_abierto", True)
        .order("dia_semana")
        .execute()
    )

    horarios = response.data
    if not horarios:
        return "Horarios no disponibles por el momento."

    # mapeo según el índice numérico que devuelve dia_semana (0 = Domingo)
    dias = ["Domingo", "Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado"]

    mensaje = "*Horario de atención:*\n\n"
    for horario in horarios:
        # recortamos usando slicing [:5] para dejar HH:MM y sacar los segundos
        mensaje += f"{dias[horario['dia_semana']]}: {horario['hora_apertura'][:5]}hs a {horario['hora_cierre'][:5]}hs\n"

    return mensaje


def consultar_disponibilidad(servicio: str, fecha: str) -> dict:
    # convertimos la fecha recibida a un objeto datetime
    fecha_dt = datetime.strptime(fecha, "%Y-%m-%d")

    # definimos el inicio y el final del día para las consultas
    inicio_dia = fecha_dt.replace(hour=0, minute=0, second=0)
    fin_dia = fecha_dt + timedelta(days=1)

    # verificamos si existe algún bloqueo que caiga en ese día
    resp_bloqueo = (
        supabase.table("bloqueo_horario")
        .select("motivo")
        .lt("fecha_hora_inicio", fin_dia.isoformat())
        .gt("fecha_hora_fin", inicio_dia.isoformat())
        .execute()
    )
    # si hay bloqueos, no ofrecemos horarios
    if resp_bloqueo.data:
        motivo = resp_bloqueo.data[0].get("motivo")
        return {"abierto": False, "motivo": motivo, "horarios": []}

    # buscamos la duración del servicio activo
    resp_servicio = (
        supabase.table("servicio")
        .select("duracion_minutos")
        .eq("nombre", servicio)
        .eq("activo", True)
        .execute()
    )
    # si el servicio no existe o no está activo, no hay horarios disponibles
    if not resp_servicio.data:
        return {"abierto": True, "horarios": []}

    duracion = resp_servicio.data[0]["duracion_minutos"]
    # convertimos el día de python al formato que usa la bd
    dia_semana_db = (fecha_dt.weekday() + 1) % 7

    # buscamos el horario de atención de ese día
    resp_horario = (
        supabase.table("horario_atencion")
        .select("hora_apertura, hora_cierre, esta_abierto")
        .eq("dia_semana", dia_semana_db)
        .execute()
    )
    # si no hay horario configurado o el local está cerrado, terminamos
    if not resp_horario.data or not resp_horario.data[0]["esta_abierto"]:
        return {"abierto": False, "horarios": []}

    horario = resp_horario.data[0]

    # combinamos la fecha con las horas de apertura y cierre
    apertura = datetime.combine(
        fecha_dt,
        datetime.strptime(horario["hora_apertura"], "%H:%M:%S").time()
    )

    cierre = datetime.combine(
        fecha_dt,
        datetime.strptime(horario["hora_cierre"], "%H:%M:%S").time()
    )

    # buscamos los turnos confirmados de ese día
    resp_turnos = (
        supabase.table("turno")
        .select("fecha_hora_inicio, fecha_hora_fin")
        .gte("fecha_hora_inicio", inicio_dia.isoformat())
        .lt("fecha_hora_inicio", fin_dia.isoformat())
        .eq("estado", "CONFIRMADO")
        .execute()
    )

    # guardamos el inicio y el final de cada turno en una lista
    ocupados = []

    for turno in resp_turnos.data:
        inicio = datetime.fromisoformat(turno["fecha_hora_inicio"]).replace(tzinfo=None)
        fin = datetime.fromisoformat(turno["fecha_hora_fin"]).replace(tzinfo=None)

        ocupados.append((inicio, fin))

    # ordenamos los turnos según su hora de inicio
    ocupados.sort(key=lambda turno: turno[0])

    # preparamos las variables para buscar horarios disponibles
    slots_libres = []
    cursor = apertura
    bloque = timedelta(minutes=duracion)

    # recorremos el horario de atención buscando espacios libres
    while cursor + bloque <= cierre:
        fin_bloque = cursor + bloque

        # comprobamos si el horario se cruza con algún turno confirmado
        se_superpone = False

        for inicio_ocupado, fin_ocupado in ocupados:
            if cursor < fin_ocupado and fin_bloque > inicio_ocupado:
                se_superpone = True
                break

        # si no se cruza con ningún turno, lo metemos a la lista
        if not se_superpone:
            slots_libres.append(cursor.strftime("%H:%M"))
        
        # avanzamos siempre 15 minutos para evaluar el siguiente horario
        cursor += timedelta(minutes=15)

    # devolvemos todos los horarios disponibles
    return {"abierto": True, "horarios": slots_libres}


def crear_turno(servicio: str, fecha_hora: str, nombre_cliente: str, telefono_cliente: str) -> bool:
    # buscamos el servicio activo y obtenemos su id y duración
    resp_servicio = (
        supabase.table("servicio")
        .select("id, duracion_minutos")
        .eq("nombre", servicio)
        .eq("activo", True)
        .execute()
    )
    # si el servicio no existe o está inactivo, no creamos el turno
    if not resp_servicio.data:
        return False

    # guardamos el id y la duración del servicio
    servicio_id = resp_servicio.data[0]["id"]
    duracion = resp_servicio.data[0]["duracion_minutos"]

    # convertimos la fecha recibida a datetime y calculamos cuándo termina el turno
    inicio = datetime.fromisoformat(fecha_hora)
    fin = inicio + timedelta(minutes=duracion)

    # guardamos el nuevo turno en la tabla
    supabase.table("turno").insert({
        "servicio_id": servicio_id,
        "fecha_hora_inicio": inicio.isoformat(),
        "fecha_hora_fin": fin.isoformat(),
        "nombre_cliente": nombre_cliente,
        "telefono_cliente": telefono_cliente,
        "estado": "CONFIRMADO",
    }).execute()

    # indicamos que el turno se creó bien
    return True


def bloquear_dia(fecha: str, motivo: str = "No especificado") -> bool:
    # convertimos la fecha recibida a un objeto datetime
    fecha_dt = datetime.strptime(fecha, "%Y-%m-%d")

    # definimos el inicio y el final del día
    inicio = fecha_dt.replace(hour=0, minute=0, second=0)
    fin = fecha_dt.replace(hour=23, minute=59, second=59)

    # guardamos el bloqueo en Supabase con su fecha y motivo
    supabase.table("bloqueo_horario").insert({
        "fecha_hora_inicio": inicio.isoformat(),
        "fecha_hora_fin": fin.isoformat(),
        "motivo": motivo,
    }).execute()

    # indicamos que el bloqueo se creó bien
    return True


def desbloquear_dia(fecha: str) -> bool:
    # convertimos la fecha recibida a un objeto datetime
    fecha_dt = datetime.strptime(fecha, "%Y-%m-%d")

    # definimos el inicio y el final del día
    inicio_dia = fecha_dt.replace(hour=0, minute=0, second=0)
    fin_dia = fecha_dt.replace(hour=23, minute=59, second=59)

    # eliminamos los bloqueos cuyo inicio se encuentre dentro de ese día
    supabase.table("bloqueo_horario").delete().gte(
        "fecha_hora_inicio", inicio_dia.isoformat()
    ).lte("fecha_hora_inicio", fin_dia.isoformat()).execute()

    # indicamos que el bloqueo se eliminó bien
    return True


def actualizar_precio(servicio: str, nuevo_precio: float) -> bool:
    # buscamos el servicio por su nombre y actualizamos el precio
    resp = (
        supabase.table("servicio")
        .update({"precio": nuevo_precio})
        .eq("nombre", servicio)
        .execute()
    )

    # si se modificó el precio de un servicio, devuelve True
    # si no, devuelve False
    return len(resp.data) > 0


def ver_turnos(fecha: str, fecha_fin: Optional[str] = None) -> str:
    # convertimos la fecha inicial a datetime
    fecha_dt = datetime.strptime(fecha, "%Y-%m-%d")

    # definimos hasta qué fecha vamos a buscar
    # si se indica una fecha final, avanzamos un día para incluirla completa
    # si no, buscamos solamente el día indicado
    if fecha_fin:
        fecha_fin_dt = datetime.strptime(fecha_fin, "%Y-%m-%d") + timedelta(days=1)
    else:
        fecha_fin_dt = fecha_dt + timedelta(days=1)

    # buscamos los turnos (y sus servicios) dentro del rango de fechas
    response = (
        supabase.table("turno")
        .select("fecha_hora_inicio, nombre_cliente, telefono_cliente, estado, servicio(nombre)")
        .gte("fecha_hora_inicio", fecha_dt.isoformat())
        .lt("fecha_hora_inicio", fecha_fin_dt.isoformat())
        .neq("estado", "CANCELADO")
        .order("fecha_hora_inicio")
        .execute()
    )

    # guardamos los turnos encontrados
    turnos = response.data
    # si no hay turnos, devolvemos un mensaje
    if not turnos:
        return "No hay turnos cargados para ese rango de fechas."

    # armamos el mensaje que muestra los turnos
    mensaje = "*Turnos:*\n\n"
    # recorremos los turnos para armar el mensaje
    for t in turnos:
        # convertimos la fecha y hora al formato día/mes y hora:minutos
        hora = datetime.fromisoformat(t["fecha_hora_inicio"]).strftime("%d/%m %H:%M")
        # obtenemos el nombre del servicio
        nombre_servicio = t["servicio"]["nombre"] if t["servicio"] else "?"
        # metemos los datos del turno al mensaje
        mensaje += f"{hora}hs - {t['nombre_cliente']} ({nombre_servicio}) - {t['estado']}\n"

    # devolvemos el mensaje completo
    return mensaje
