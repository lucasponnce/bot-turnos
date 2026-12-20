import os
from fastapi import FastAPI, Request, HTTPException, Query, BackgroundTasks
from fastapi.responses import PlainTextResponse
from dotenv import load_dotenv
from database import supabase
import httpx
import traceback

from services_db import crear_turno, bloquear_dia, desbloquear_dia, actualizar_precio, ver_turnos
from gemini_ai import generar_respuesta, generar_respuesta_admin

load_dotenv()

app = FastAPI(title="WhatsApp Bot")

VERIFY_TOKEN = os.getenv("WHATSAPP_VERIFY_TOKEN")
WHATSAPP_API_TOKEN = os.getenv("WHATSAPP_API_TOKEN")
WHATSAPP_PHONE_NUMBER_ID = os.getenv("WHATSAPP_PHONE_NUMBER_ID")

@app.get("/webhook", response_class=PlainTextResponse)
async def verify_webhook(
    hub_mode: str = Query(None, alias="hub.mode"),
    hub_verify_token: str = Query(None, alias="hub.verify_token"),
    hub_challenge: str = Query(None, alias="hub.challenge"),
):

    if hub_mode == "subscribe" and hub_verify_token == VERIFY_TOKEN:
        print("Anda piola")
        return hub_challenge
    else:
        raise HTTPException(status_code=403, detail="Se rompió algo rey)")

async def send_whatsapp_message(to: str, text: str):
    if to.startswith("549") and len(to) == 13:
        to = "54" + to[3:]

    url = f"https://graph.facebook.com/v22.0/{WHATSAPP_PHONE_NUMBER_ID}/messages"
    headers = {
        "Authorization": f"Bearer {WHATSAPP_API_TOKEN}",
        "Content-Type": "application/json",
    }
    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": to,
        "type": "text",
        "text": {"preview_url": False, "body": text},
    }

    async with httpx.AsyncClient() as client:
        response = await client.post(url, json=payload, headers=headers)
        print(f"Status envío WhatsApp: {response.status_code}")
        print(f"Respuesta API Meta: {response.json()}")
        return response.json()

NUMERO_BARBERO = "5493534211524"

async def procesar_mensaje(destinatario: str, texto_recibido: str, sender_id: str):
    if sender_id == NUMERO_BARBERO:
        resultado = generar_respuesta_admin(destinatario, texto_recibido)

        res = await send_whatsapp_message(destinatario, resultado.respuesta_texto)
        print("Resultado envío (admin):", res)

        if resultado.accion == "confirmacion":
            if resultado.accion_a_confirmar == "bloquear_dia":
                bloquear_dia(resultado.fecha, resultado.motivo or "No especificado")

            elif resultado.accion_a_confirmar == "desbloquear_dia":
                desbloquear_dia(resultado.fecha)

            elif resultado.accion_a_confirmar == "actualizar_precio":
                actualizar_precio(resultado.servicio, resultado.nuevo_precio)

        if resultado.accion == "ver_turnos":
            listado = ver_turnos(resultado.fecha, resultado.fecha_fin)
            await send_whatsapp_message(destinatario, listado)
        
    else:
        resultado = generar_respuesta(destinatario, texto_recibido)
        print(f"tipo_mensaje: {resultado.tipo_mensaje} | datos: {resultado.datos_reserva}")

        res = await send_whatsapp_message(destinatario, resultado.respuesta_texto)
        print("Resultado envío:", res)

        if resultado.tipo_mensaje == "confirmacion":
            datos = resultado.datos_reserva
            if datos.servicio and datos.fecha_hora and datos.nombre_cliente:
                exito = crear_turno(datos.servicio, datos.fecha_hora, datos.nombre_cliente, destinatario)
                if not exito:
                    await send_whatsapp_message(destinatario, "Hubo un problema al guardar tu turno, ¿podés reintentar?")
            else:
                print("Confirmación con datos incompletos, no se guarda turno:", datos)


@app.post("/webhook")
async def receive_message(request: Request, background_tasks: BackgroundTasks):
    body = await request.json()

    try:
        entries = body.get("entry", [])
        for entry in entries:
            for change in entry.get("changes", []):
                value = change.get("value", {})

                if "messages" in value:
                    for msg in value["messages"]:
                        sender_id = msg.get("from")
                        msg_type = msg.get("type")

                        NUMERO_AUTORIZADO = "5493534096695"

                        if msg_type == "text":
                            texto_recibido = (
                                msg.get("text", {}).get("body", "").lower()
                            )
                            print(
                                f"Mensaje de {sender_id}: '{texto_recibido}'"
                            )

                            destinatario = (
                                NUMERO_AUTORIZADO if sender_id == "16315551181" else sender_id
                            )

                            background_tasks.add_task(procesar_mensaje, destinatario, texto_recibido, sender_id)

    except Exception as e:
        print("Error procesando webhook:")
        traceback.print_exc()

    return {"status": "ok"}

@app.get("/test-db")
def test_db():
    response = (
        supabase.table("servicio").select("*").eq("activo", True).execute()
    
    )
    return {"servicios": response.data}
