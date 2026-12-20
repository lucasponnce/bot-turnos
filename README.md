# Bot de Turnos - LP Peluquería

Bot de WhatsApp para **LP Peluquería** desarrollado en Python con FastAPI, Gemini y Supabase. Permite que los clientes consulten servicios y reserven turnos por chat, y que el dueño gestione el negocio desde el mismo número.

## Objetivo

Automatizar la atención por WhatsApp de la peluquería para responder consultas, mostrar horarios libres reales y registrar turnos sin intervención manual.

En lugar de dejar que la IA invente precios u horarios, el bot consulta los datos reales en Supabase (servicios, horarios de atención, bloqueos y turnos ya confirmados) antes de responder.

## Alcance del sistema

1. Webhook de WhatsApp (`GET /webhook` para verificación y `POST /webhook` para recibir mensajes)
2. Diferenciación automática entre mensajes de clientes y del dueño (`NUMERO_BARBERO`)
3. Respuestas estructuradas con Gemini usando esquemas Pydantic (`RespuestaBot` y `RespuestaAdmin`)
4. Consulta de disponibilidad cruzando servicios, horarios de atención, días bloqueados y turnos confirmados
5. Historial de conversación guardado en Supabase con una vigencia de 24 horas
6. Funciones administrativas por chat: bloquear/desbloquear días, cambiar precios y ver turnos

## Tecnologías

- Base de datos: Supabase (PostgreSQL)
- Backend: Python 3 + FastAPI + Uvicorn
- Cliente HTTP asíncrono: `httpx`
- Inteligencia Artificial: Google Gemini (`google-genai`, modelo `gemini-3.5-flash-lite`)
- Validación de datos: Pydantic
- Configuración: `python-dotenv`
- Pruebas: `pytest`

## Arquitectura (visión general)

El proyecto está organizado en módulos dentro de `app/`:

1. **`app/main.py`** — punto de entrada de la API. Expone `/webhook` y `/test-db`, y despacha cada mensaje en segundo plano según sea cliente o administrador.
2. **`app/config.py`** — carga las variables de entorno desde `.env` para que no haya claves ni teléfonos fijos en el código.
3. **`app/db/`** — conexión con Supabase (`client.py`) y funciones para leer y modificar servicios, horarios, bloqueos, turnos e historial (`services.py`).
4. **`app/ai/`** — esquemas de respuesta (`schemas.py`), instrucciones del sistema para clientes y dueño (`prompts.py`) y llamadas a Gemini (`service.py`).
5. **`app/whatsapp/`** — envío de mensajes a la API de Meta y normalización de números argentinos (`client.py`).

## Modelo de datos

El sistema trabaja con 5 tablas en Supabase:

- `servicio` — catálogo de servicios activos (`id`, `nombre`, `duracion_minutos`, `precio`, `activo`).
- `horario_atencion` — días y franjas en las que atiende la peluquería (`dia_semana`, `hora_apertura`, `hora_cierre`, `esta_abierto`).
- `turno` — reservas confirmadas (`servicio_id`, `fecha_hora_inicio`, `fecha_hora_fin`, `nombre_cliente`, `telefono_cliente`, `estado`).
- `bloqueo_horario` — días o rangos bloqueados por imprevistos o cierres (`fecha_hora_inicio`, `fecha_hora_fin`, `motivo`).
- `conversacion` — historial de mensajes por cliente (`telefono_cliente`, `historial`, `ultima_actividad`).

## Cómo levantar el entorno

### 1. Variables de entorno

Copiar `.env.example` a `.env` en la raíz del proyecto y completar con los valores reales:

```bash
cp .env.example .env
```

### 2. Instalar dependencias

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 3. Correr las pruebas

```bash
pytest
```

### 4. Levantar el servidor

```bash
uvicorn app.main:app --reload --port 8000
```

- Prueba de conexión con la base de datos: `http://localhost:8000/test-db`
- Webhook para WhatsApp: `http://localhost:8000/webhook`
- Documentación interactiva (Swagger): `http://localhost:8000/docs`

## Estructura del proyecto

```text
bot-turnos/
├── app/
│   ├── __init__.py
│   ├── main.py
│   ├── config.py
│   ├── db/
│   │   ├── __init__.py
│   │   ├── client.py
│   │   └── services.py
│   ├── ai/
│   │   ├── __init__.py
│   │   ├── schemas.py
│   │   ├── prompts.py
│   │   └── service.py
│   └── whatsapp/
│       ├── __init__.py
│       └── client.py
├── tests/
│   └── test_whatsapp.py
├── .env.example
├── .gitignore
├── pytest.ini
├── requirements.txt
└── README.md
```