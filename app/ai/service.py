import time
from google import genai
from google.genai import types
from app.config import GEMINI_API_KEY
from app.db.services import obtener_historial, guardar_historial, consultar_disponibilidad
from app.ai.schemas import DatosReserva, RespuestaBot, RespuestaAdmin
from app.ai.prompts import armar_system_prompt, armar_system_prompt_admin

client = genai.Client(api_key=GEMINI_API_KEY)


def _serializar_historial(chat) -> list:
    return [
        {"role": c.role, "parts": [{"text": p.text} for p in c.parts]}
        for c in chat.get_history()
    ]


def generar_respuesta(telefono_cliente: str, mensaje: str) -> RespuestaBot:
    t0 = time.time()
    historial = obtener_historial(telefono_cliente)
    print(f"⏱ obtener_historial: {time.time() - t0:.2f}s")

    chat = client.chats.create(
        model="gemini-3.5-flash-lite",
        history=historial,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=RespuestaBot,
            system_instruction=armar_system_prompt(),
        ),
    )

    t1 = time.time()
    intentos_maximos = 2
    for intento in range(intentos_maximos):
        try:
            response = chat.send_message(mensaje)
            break
        except Exception as e:
            print(f"Intento {intento + 1} falló: {type(e).__name__}: {e}")
            if intento != intentos_maximos - 1:
                time.sleep(3)
    else:
        return RespuestaBot(
            tipo_mensaje="consulta",
            respuesta_texto="Estamos presentando problemas técnicos. Escribinos en unos minutos.",
            datos_reserva=DatosReserva(),
        )
    print(f"⏱ primera llamada a Gemini: {time.time() - t1:.2f}s")

    resultado = RespuestaBot.model_validate_json(response.text)

    if resultado.necesita_disponibilidad and resultado.datos_reserva.servicio and resultado.fecha_a_consultar:
        t2 = time.time()
        disponibilidad = consultar_disponibilidad(
            resultado.datos_reserva.servicio,
            resultado.fecha_a_consultar,
        )
        print(f"⏱ consultar_disponibilidad: {time.time() - t2:.2f}s")

        if not disponibilidad["abierto"]:
            motivo = disponibilidad.get("motivo")
            detalle_motivo = f" por: {motivo}" if motivo else ""
            mensaje_horarios = (
                f"Ese día ({resultado.fecha_a_consultar}) no atendemos, está cerrado{detalle_motivo}. "
                "Avisale al cliente explícitamente que no atienden ese día (no digas 'sin disponibilidad')."
            )
        else:
            horarios_libres = disponibilidad["horarios"]
            mensaje_horarios = (
                f"Horarios disponibles ese día: {', '.join(horarios_libres) or 'ninguno'}. "
                "Respondé al cliente ofreciéndole estas opciones."
            )

        t3 = time.time()
        response = chat.send_message(mensaje_horarios)
        resultado = RespuestaBot.model_validate_json(response.text)
        print(f"⏱ segunda llamada a Gemini: {time.time() - t3:.2f}s")

    guardar_historial(telefono_cliente, _serializar_historial(chat))
    return resultado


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
    guardar_historial(telefono_barbero, _serializar_historial(chat))
    return resultado
