import httpx
from app.config import WHATSAPP_API_TOKEN, WHATSAPP_PHONE_NUMBER_ID


def normalizar_numero_ar(telefono: str) -> str:
    if telefono.startswith("549") and len(telefono) == 13:
        return "54" + telefono[3:]
    return telefono


async def send_whatsapp_message(to: str, text: str) -> dict:
    to = normalizar_numero_ar(to)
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
