import traceback
from fastapi import FastAPI, Request, HTTPException, Query, BackgroundTasks
from fastapi.responses import PlainTextResponse

from app.config import WHATSAPP_VERIFY_TOKEN, NUMERO_BARBERO, NUMERO_AUTORIZADO, WHATSAPP_TEST_SENDER_ID
from app.db.client import supabase
from app.db.services import crear_turno, bloquear_dia, desbloquear_dia, actualizar_precio, ver_turnos
from app.ai.service import generar_respuesta, generar_respuesta_admin
from app.whatsapp.client import send_whatsapp_message

app = FastAPI(title="WhatsApp Bot")


@app.get("/webhook", response_class=PlainTextResponse)
async def verify_webhook(
    hub_mode: str = Query(None, alias="hub.mode"),
    hub_verify_token: str = Query(None, alias="hub.verify_token"),
    hub_challenge: str = Query(None, alias="hub.challenge"),
):
    if hub_mode == "subscribe" and hub_verify_token == WHATSAPP_VERIFY_TOKEN:
        print("Anda piola")
        return hub_challenge
    raise HTTPException(status_code=403, detail="Se rompió algo rey")


async def procesar_mensaje(destinatario: str, texto_recibido: str, sender_id: str):
    if sender_id == NUMERO_BARBERO:
        resultado = generar_respuesta_admin(destinatario, texto_recibido)
        await send_whatsapp_message(destinatario, resultado.respuesta_texto)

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
        await send_whatsapp_message(destinatario, resultado.respuesta_texto)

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
        for entry in body.get("entry", []):
            for change in entry.get("changes", []):
                value = change.get("value", {})
                for msg in value.get("messages", []):
                    if msg.get("type") == "text":
                        sender_id = msg.get("from")
                        texto_recibido = msg.get("text", {}).get("body", "").lower()
                        print(f"Mensaje de {sender_id}: '{texto_recibido}'")

                        destinatario = NUMERO_AUTORIZADO if sender_id == WHATSAPP_TEST_SENDER_ID else sender_id
                        background_tasks.add_task(procesar_mensaje, destinatario, texto_recibido, sender_id)
    except Exception:
        print("Error procesando webhook:")
        traceback.print_exc()

    return {"status": "ok"}


@app.get("/test-db")
def test_db():
    response = supabase.table("servicio").select("*").eq("activo", True).execute()
    return {"servicios": response.data}
