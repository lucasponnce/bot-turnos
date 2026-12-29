from datetime import datetime, timedelta, timezone
from typing import Optional
from app.db.client import supabase

VENTANA_HORAS = 24


def obtener_servicios_texto() -> str:
    response = (
        supabase.table("servicio")
        .select("id, nombre, duracion_minutos, precio")
        .eq("activo", True)
        .execute()
    )

    servicios = response.data
    if not servicios:
        return "Actualmente no tenemos servicios disponibles."

    mensaje = "*Nuestros servicios disponibles son:*\n\n"
    for i, servicio in enumerate(servicios, 1):
        mensaje += f"*{i}. {servicio['nombre']}*\n"
        mensaje += f"Duración: {servicio['duracion_minutos']} minutos\n"
        mensaje += f"Precio: ${servicio['precio']}\n\n"

    mensaje += "Escribí el *nombre* o *número* del servicio que querés reservar."
    return mensaje


def obtener_historial(telefono_cliente: str) -> list:
    response = (
        supabase.table("conversacion")
        .select("historial, ultima_actividad")
        .eq("telefono_cliente", telefono_cliente)
        .execute()
    )

    filas = response.data
    if not filas:
        return []

    fila = filas[0]
    ultima_actividad = datetime.fromisoformat(fila["ultima_actividad"])

    if datetime.now(timezone.utc) - ultima_actividad > timedelta(hours=VENTANA_HORAS):
        return []

    return fila["historial"]


def guardar_historial(telefono_cliente: str, historial: list):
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

    dias = ["Domingo", "Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado"]

    mensaje = "*Horario de atención:*\n\n"
    for horario in horarios:
        mensaje += f"{dias[horario['dia_semana']]}: {horario['hora_apertura'][:5]}hs a {horario['hora_cierre'][:5]}hs\n"

    return mensaje


def consultar_disponibilidad(servicio: str, fecha: str) -> dict:
    fecha_dt = datetime.strptime(fecha, "%Y-%m-%d")
    inicio_dia = fecha_dt.replace(hour=0, minute=0, second=0)
    fin_dia = fecha_dt + timedelta(days=1)

    resp_bloqueo = (
        supabase.table("bloqueo_horario")
        .select("motivo")
        .lt("fecha_hora_inicio", fin_dia.isoformat())
        .gt("fecha_hora_fin", inicio_dia.isoformat())
        .execute()
    )
    if resp_bloqueo.data:
        return {"abierto": False, "motivo": resp_bloqueo.data[0].get("motivo"), "horarios": []}

    resp_servicio = (
        supabase.table("servicio")
        .select("duracion_minutos")
        .eq("nombre", servicio)
        .eq("activo", True)
        .execute()
    )
    if not resp_servicio.data:
        return {"abierto": True, "horarios": []}

    duracion = resp_servicio.data[0]["duracion_minutos"]
    dia_semana_db = (fecha_dt.weekday() + 1) % 7

    resp_horario = (
        supabase.table("horario_atencion")
        .select("hora_apertura, hora_cierre, esta_abierto")
        .eq("dia_semana", dia_semana_db)
        .execute()
    )
    if not resp_horario.data or not resp_horario.data[0]["esta_abierto"]:
        return {"abierto": False, "horarios": []}

    apertura = datetime.combine(fecha_dt, datetime.strptime(resp_horario.data[0]["hora_apertura"], "%H:%M:%S").time())
    cierre = datetime.combine(fecha_dt, datetime.strptime(resp_horario.data[0]["hora_cierre"], "%H:%M:%S").time())

    resp_turnos = (
        supabase.table("turno")
        .select("fecha_hora_inicio, fecha_hora_fin")
        .gte("fecha_hora_inicio", inicio_dia.isoformat())
        .lt("fecha_hora_inicio", fin_dia.isoformat())
        .eq("estado", "CONFIRMADO")
        .execute()
    )
    ocupados = sorted(
        [
            (
                datetime.fromisoformat(t["fecha_hora_inicio"]).replace(tzinfo=None),
                datetime.fromisoformat(t["fecha_hora_fin"]).replace(tzinfo=None),
            )
            for t in resp_turnos.data
        ],
        key=lambda t: t[0],
    )

    slots_libres = []
    cursor = apertura
    bloque = timedelta(minutes=duracion)

    while cursor + bloque <= cierre:
        fin_bloque = cursor + bloque
        se_superpone = any(
            cursor < fin_ocupado and fin_bloque > inicio_ocupado
            for inicio_ocupado, fin_ocupado in ocupados
        )
        if not se_superpone:
            # si el horario está libre, lo agregamos a los disponibles
            slots_libres.append(cursor.strftime("%H:%M"))
        
        # avanzamos siempre 15 minutos para evaluar el siguiente horario
        cursor += timedelta(minutes=15)

    return {"abierto": True, "horarios": slots_libres}


def crear_turno(servicio: str, fecha_hora: str, nombre_cliente: str, telefono_cliente: str) -> bool:
    resp_servicio = (
        supabase.table("servicio")
        .select("id, duracion_minutos")
        .eq("nombre", servicio)
        .eq("activo", True)
        .execute()
    )
    if not resp_servicio.data:
        return False

    servicio_id = resp_servicio.data[0]["id"]
    duracion = resp_servicio.data[0]["duracion_minutos"]

    inicio = datetime.fromisoformat(fecha_hora)
    fin = inicio + timedelta(minutes=duracion)

    supabase.table("turno").insert({
        "servicio_id": servicio_id,
        "fecha_hora_inicio": inicio.isoformat(),
        "fecha_hora_fin": fin.isoformat(),
        "nombre_cliente": nombre_cliente,
        "telefono_cliente": telefono_cliente,
        "estado": "CONFIRMADO",
    }).execute()

    return True


def bloquear_dia(fecha: str, motivo: str = "No especificado") -> bool:
    fecha_dt = datetime.strptime(fecha, "%Y-%m-%d")
    inicio = fecha_dt.replace(hour=0, minute=0, second=0)
    fin = fecha_dt.replace(hour=23, minute=59, second=59)

    supabase.table("bloqueo_horario").insert({
        "fecha_hora_inicio": inicio.isoformat(),
        "fecha_hora_fin": fin.isoformat(),
        "motivo": motivo,
    }).execute()
    return True


def desbloquear_dia(fecha: str) -> bool:
    fecha_dt = datetime.strptime(fecha, "%Y-%m-%d")
    inicio_dia = fecha_dt.replace(hour=0, minute=0, second=0)
    fin_dia = fecha_dt.replace(hour=23, minute=59, second=59)

    supabase.table("bloqueo_horario").delete().gte(
        "fecha_hora_inicio", inicio_dia.isoformat()
    ).lte("fecha_hora_inicio", fin_dia.isoformat()).execute()
    return True


def actualizar_precio(servicio: str, nuevo_precio: float) -> bool:
    resp = (
        supabase.table("servicio")
        .update({"precio": nuevo_precio})
        .eq("nombre", servicio)
        .execute()
    )
    return len(resp.data) > 0


def ver_turnos(fecha: str, fecha_fin: Optional[str] = None) -> str:
    fecha_dt = datetime.strptime(fecha, "%Y-%m-%d")
    fecha_fin_dt = (
        datetime.strptime(fecha_fin, "%Y-%m-%d") + timedelta(days=1)
        if fecha_fin
        else fecha_dt + timedelta(days=1)
    )

    response = (
        supabase.table("turno")
        .select("fecha_hora_inicio, nombre_cliente, telefono_cliente, estado, servicio(nombre)")
        .gte("fecha_hora_inicio", fecha_dt.isoformat())
        .lt("fecha_hora_inicio", fecha_fin_dt.isoformat())
        .neq("estado", "CANCELADO")
        .order("fecha_hora_inicio")
        .execute()
    )

    turnos = response.data
    if not turnos:
        return "No hay turnos cargados para ese rango de fechas."

    mensaje = "*Turnos:*\n\n"
    for t in turnos:
        hora = datetime.fromisoformat(t["fecha_hora_inicio"]).strftime("%d/%m %H:%M")
        nombre_servicio = t["servicio"]["nombre"] if t["servicio"] else "?"
        mensaje += f"{hora}hs - {t['nombre_cliente']} ({nombre_servicio}) - {t['estado']}\n"

    return mensaje
