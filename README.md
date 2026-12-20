# Bot de Turnos — LP Peluquería

Bot conversacional para WhatsApp (Meta Cloud API) desarrollado en Python con FastAPI, Gemini (`google-genai`) y Supabase, orientado a la consulta de servicios, verificación de disponibilidad, reserva de turnos y gestión básica por parte del dueño.

## Objetivo

Automatizar la atención de clientes para **LP Peluquería** mediante respuestas estructuradas con Gemini (usando esquemas Pydantic) y persistencia en Supabase, evitando que el modelo invente precios, horarios o turnos libres.

## Alcance del sistema

1. Webhook de WhatsApp (`GET /webhook` para verificación y `POST /webhook` para recepción asíncrona con `BackgroundTasks`)
2. Enrutamiento diferenciado entre clientes y administrador (identificado por `NUMERO_BARBERO`)
3. Generación de respuestas JSON tipadas con `RespuestaBot` y `RespuestaAdmin`
4. Consulta dinámica de disponibilidad cruzando `servicio`, `horario_atencion` y `turno` confirmados
5. Historial conversacional persistido en Supabase con ventana de vigencia de 24 horas
6. Acciones administrativas por chat: bloquear/desbloquear días, actualizar precios de servicios y listar turnos

## Tecnologías

- Backend: Python 3 + FastAPI + Uvicorn
- Cliente HTTP asíncrono: `httpx`
- IA / Structured Outputs: `google-genai` (`gemini-3.5-flash-lite`) + Pydantic
- Base de datos: Supabase (`supabase-py`)
- Configuración: `python-dotenv`

## Arquitectura (visión general)

- **`main.py`** — expone `/webhook` y `/test-db`, envía mensajes a la Graph API de WhatsApp (`v22.0`) y despacha `procesar_mensaje` en segundo plano según sea cliente o admin.
- **`gemini_ai.py`** — arma los system prompts con catálogo y horarios reales, crea sesiones de chat con historial y valida respuestas contra `RespuestaBot` o `RespuestaAdmin`. Si `necesita_disponibilidad` es `true`, consulta `consultar_disponibilidad` y hace una segunda pasada con el modelo.
- **`services_db.py`** — encapsula las consultas y mutaciones sobre Supabase (`servicio`, `conversacion`, `horario_atencion`, `turno`, `bloqueo_horario`).
- **`database.py`** — inicializa y valida el cliente de Supabase a partir de `.env`.

## Modelo de datos

Tablas utilizadas en Supabase:

- `servicio` — catálogo activo (`id`, `nombre`, `duracion_minutos`, `precio`, `activo`).
- `horario_atencion` — franjas por `dia_semana`, `hora_apertura`, `hora_cierre` y `esta_abierto`.
- `turno` — reservas con `servicio_id`, `fecha_hora_inicio`, `fecha_hora_fin`, `nombre_cliente`, `telefono_cliente` y `estado`.
- `bloqueo_horario` — rangos bloqueados (`fecha_hora_inicio`, `fecha_hora_fin`, `motivo`).
- `conversacion` — historial serializado por `telefono_cliente` y `ultima_actividad`.

## Cómo levantar el entorno

### 1. Variables de entorno

Crear un archivo `.env` en la raíz del proyecto (no se versiona):

```env
SUPABASE_URL=
SUPABASE_KEY=
GEMINI_API_KEY=
WHATSAPP_VERIFY_TOKEN=
WHATSAPP_API_TOKEN=
WHATSAPP_PHONE_NUMBER_ID=
```

### 2. Entorno virtual y dependencias

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install fastapi uvicorn httpx pydantic python-dotenv supabase google-genai
```

### 3. Levantar el servidor

```bash
uvicorn main:app --reload --port 8000
```

- Verificación de DB: `http://localhost:8000/test-db`
- Webhook: `http://localhost:8000/webhook` (exponer con túnel HTTPS para Meta)

## Estructura del proyecto

```text
bot-turnos/
├── .gitignore
├── README.md
├── .env
├── database.py
├── gemini_ai.py
├── main.py
└── services_db.py
```

## Pendientes / observaciones técnicas

- [ ] Mover `NUMERO_BARBERO` y `NUMERO_AUTORIZADO` a variables de entorno.
- [ ] Revisar `consultar_disponibilidad` en `services_db.py` (la anotación indica `list[str]`, pero retorna un `dict` con `abierto` y `horarios`, y aún no filtra `bloqueo_horario`).
- [ ] Agregar `requirements.txt` y `.env.example`.