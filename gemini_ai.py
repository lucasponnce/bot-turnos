from dotenv import load_dotenv
from services_db import obtener_historial, guardar_historial, obtener_servicios_texto, obtener_horarios_texto, consultar_disponibilidad
from google import genai
from google.genai import types
from pydantic import BaseModel
from typing import Literal, Optional
from datetime import date

import os
import time
import time as time_module

load_dotenv()

client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY"))

class DatosReserva(BaseModel):
    servicio: Optional[str] = None
    fecha_hora: Optional[str] = None
    nombre_cliente: Optional[str] = None

class RespuestaBot(BaseModel):
    tipo_mensaje: Literal["consulta", "intencion_reserva", "confirmacion"]
    respuesta_texto: str
    datos_reserva: DatosReserva
    necesita_disponibilidad: bool = False
    fecha_a_consultar: Optional[str] = None

class RespuestaAdmin(BaseModel):
    accion: Literal["consulta", "bloquear_dia", "desbloquear_dia", "actualizar_precio", "ver_turnos", "confirmacion"]
    accion_a_confirmar: Optional[Literal["bloquear_dia", "desbloquear_dia", "actualizar_precio"]] = None
    respuesta_texto: str
    fecha: Optional[str] = None # esto es para bloquear, desbloquear y ver turnos en un día puntual
    fecha_fin: Optional[str] = None # esto para ver turnos con rango de días
    motivo: Optional[str] = None # esto para bloquear, un motivo opcional
    servicio: Optional[str] = None
    nuevo_precio: Optional[float] = None

def generar_respuesta(telefono_cliente: str, mensaje: str) -> RespuestaBot:
    t0 = time_module.time()
    historial = obtener_historial(telefono_cliente)
    print(f"⏱ obtener_historial: {time_module.time() - t0:.2f}s")

    chat = client.chats.create(
        model="gemini-3.5-flash-lite",
        history=historial,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=RespuestaBot,
            system_instruction=armar_system_prompt(),
        ),
    )

    t1 = time_module.time()
    intentos_maximos = 2
    for intento in range(intentos_maximos):
        try:
            response = chat.send_message(mensaje)
            break
        except Exception as e:
            print(f"Intento {intento + 1} falló: {type(e).__name__}: {e}")
            print(f"Detalle completo: {repr(e)}")
            if intento != intentos_maximos - 1:
                time.sleep(3)
    else:
        return RespuestaBot(
            tipo_mensaje="consulta",
            respuesta_texto="Estamos presentando problemas técnicos. Escribinos en unos minutos.",
            datos_reserva=DatosReserva(),
        )
    print(f"⏱ primera llamada a Gemini: {time_module.time() - t1:.2f}s")

    resultado = RespuestaBot.model_validate_json(response.text)

    if resultado.necesita_disponibilidad and resultado.datos_reserva.servicio and resultado.fecha_a_consultar:
        t2 = time_module.time()
        disponibilidad = consultar_disponibilidad(
            resultado.datos_reserva.servicio,
            resultado.fecha_a_consultar,
        )
        print(f"⏱ consultar_disponibilidad: {time_module.time() - t2:.2f}s")

        if not disponibilidad["abierto"]:
            mensaje_horarios = (
                f"Ese día ({resultado.fecha_a_consultar}) no atendemos, está cerrado. "
                "Avisale al cliente explícitamente que no atienden ese día (no digas 'sin disponibilidad')."
            )
        else:
            horarios_libres = disponibilidad["horarios"]
            mensaje_horarios = f"Horarios disponibles ese día: {', '.join(horarios_libres) or 'ninguno'}. Respondé al cliente ofreciéndole estas opciones."

        t3 = time_module.time()
        response = chat.send_message(mensaje_horarios)
        resultado = RespuestaBot.model_validate_json(response.text)
        print(f"⏱ segunda llamada a Gemini: {time_module.time() - t3:.2f}s")

    nuevo_historial = []
    for c in chat.get_history():
        partes_como_dict = []
        for p in c.parts:
            partes_como_dict.append({"text": p.text})
        mensaje_como_dict = {"role": c.role, "parts": partes_como_dict}
        nuevo_historial.append(mensaje_como_dict)

    guardar_historial(telefono_cliente, nuevo_historial)

    return resultado

def armar_system_prompt() -> str:
    catalogo = obtener_servicios_texto()
    horarios = obtener_horarios_texto()
    hoy = date.today().strftime("%Y-%m-%d")

    return f"""Sos el asistente virtual de una barbería llamada LP Peluquería. Atendés por WhatsApp a clientes que quieren
información sobre servicios o reservar un turno.

Tu tono es cordial, directo y breve — como hablaría un barbero por WhatsApp, no un call center.
Evitá formalismos excesivos.

HOY ES: {hoy}

INFORMACIÓN REAL DEL NEGOCIO (usá solo estos datos, nunca inventes servicios, precios u horarios):

{catalogo}

{horarios}

REGLAS IMPORTANTES:
- Nunca confirmes un turno como reservado en tu respuesta hasta que el cliente confirme explícitamente
  los datos completos (servicio, fecha, hora, nombre).
- Si el cliente pide un horario fuera del horario de atención, avisale y ofrecé alternativas dentro
  del horario real.
- Si falta algún dato para la reserva (servicio, fecha/hora o nombre), preguntalo antes de avanzar.
- Cuando el cliente confirme todos los datos, marcá tipo_mensaje como "confirmacion".
- Si el cliente pregunta por disponibilidad de un horario, o ya tenés el servicio y la fecha
  que quiere pero no sabés qué horarios hay libres, marcá "necesita_disponibilidad": true
  y completá "fecha_a_consultar" en formato YYYY-MM-DD. No inventes horarios vos mismo.
- Si ya hay mensajes previos en esta conversación, NO vuelvas a saludar ("Hola", "¡Hola de nuevo!", etc.)
  en cada respuesta. Saludá una sola vez, al principio de la conversación. Continuá el hilo de forma
  natural, como lo haría una persona que ya está en medio de una charla.
- Si el día consultado corresponde a un día cerrado (según el horario de atención) o está bloqueado
  por un imprevisto, decilo explícitamente ("no atendemos los domingos", "ese día no vamos a estar
  por [motivo]") — nunca lo redactes como "no hay horarios disponibles", que suena a que sí atienden
  pero está lleno.
"""

def armar_system_prompt_admin() -> str:
    catalogo = obtener_servicios_texto()
    hoy = date.today().strftime("%Y-%m-%d")

    return f"""Sos el asistente personal del dueño de LP Peluquería. Le hablás directamente a él,
no a un cliente — tu trabajo es ayudarlo a gestionar el negocio por WhatsApp: bloquear/desbloquear
días, actualizar precios de servicios, y mostrarle sus turnos.

HOY ES: {hoy}

CATÁLOGO ACTUAL DE SERVICIOS:
{catalogo}

REGLAS:
- Si te pide bloquear un día (ej. "mañana no atiendo", "el 15 no trabajo"), identificá la fecha
  real en formato YYYY-MM-DD y marcá accion="bloquear_dia", completando fecha y motivo (si lo dio,
  si no, motivo puede quedar vacío).
- Si te pide desbloquear un día ya bloqueado, marcá accion="desbloquear_dia" con la fecha.
- Si te pide cambiar el precio de un servicio, marcá accion="actualizar_precio" con servicio y
  nuevo_precio. Usá el nombre EXACTO del servicio tal como aparece en el catálogo de arriba.
- Si te pide ver los turnos de un día o rango de días, marcá accion="ver_turnos" con fecha
  (y fecha_fin si es un rango).
- Para bloquear, desbloquear o actualizar precio: primero repetile los datos y pedile que confirme
  antes de marcar accion="confirmacion". Para ver_turnos, no hace falta confirmación, ejecutá directo.
- Tu tono es directo y práctico, sin formalismos — le hablás a alguien que ya conocés.
- Cuando marques accion="confirmacion", completá también accion_a_confirmar indicando
  cuál de las tres operaciones (bloquear_dia, desbloquear_dia, actualizar_precio) estás confirmando.
"""

def generar_respuesta_admin(telefono_barbero: str, mensaje: str) -> RespuestaAdmin:
    historial = obtener_historial(telefono_barbero)

    chat = client.chats.create(
        model="gemini-3.5-flash-lite",
        history=historial,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=RespuestaAdmin,
            system_instruction=armar_system_prompt_admin(),
        ),
    )

    intentos_maximos = 2
    for intento in range(intentos_maximos):
        try:
            response = chat.send_message(mensaje)
            break
        except Exception as e:
            print(f"Intento {intento + 1} falló: {e}")
            if intento != intentos_maximos - 1:
                time.sleep(3)
    else:
        return RespuestaAdmin(
            accion="consulta",
            respuesta_texto="Estamos con problemas técnicos. Probá de nuevo en unos minutos.",
        )

    resultado = RespuestaAdmin.model_validate_json(response.text)

    nuevo_historial = []
    for c in chat.get_history():
            partes_como_dict = []
            for p in c.parts:
                partes_como_dict.append({"text": p.text})
            mensaje_como_dict = {"role": c.role, "parts": partes_como_dict}
            nuevo_historial.append(mensaje_como_dict)

    guardar_historial(telefono_barbero, nuevo_historial)

    return resultado
