from pydantic import BaseModel
from typing import Literal, Optional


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
    fecha: Optional[str] = None
    fecha_fin: Optional[str] = None
    motivo: Optional[str] = None
    servicio: Optional[str] = None
    nuevo_precio: Optional[float] = None
