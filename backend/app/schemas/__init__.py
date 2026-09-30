from datetime import date, time, datetime
from decimal import Decimal
from typing import Literal, Optional, List
from uuid import UUID
from pydantic import BaseModel, EmailStr, Field, model_validator

# Valores de dominio compartidos con los CheckConstraint de los modelos
Rol = Literal["admin", "recepcionista", "entrenador", "socio"]
EstadoPago = Literal["pagado", "pendiente", "vencido", "anulado"]
MetodoPago = Literal["efectivo", "transferencia", "debito", "credito", "mercadopago"]
TipoAsistencia = Literal["musculacion", "clase", "libre"]

# Política de contraseñas: mínimo 8 caracteres. Se admiten letras, números y
# caracteres especiales, sin restricción de repetición.
PASSWORD_MIN_LENGTH = 8


# ==================== AUTH ====================
class LoginRequest(BaseModel):
    email: EmailStr
    password: str

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: "UsuarioResponse"

class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=PASSWORD_MIN_LENGTH, max_length=72)
    nombre: str = Field(min_length=1, max_length=100)
    rol: Rol = "recepcionista"

class UsuarioUpdate(BaseModel):
    nombre: Optional[str] = Field(default=None, min_length=1, max_length=100)
    rol: Optional[Rol] = None
    activo: Optional[bool] = None
    password: Optional[str] = Field(default=None, min_length=PASSWORD_MIN_LENGTH, max_length=72)


# ==================== USUARIOS ====================
class UsuarioResponse(BaseModel):
    id: UUID
    email: str
    nombre: str
    rol: str
    activo: bool
    model_config = {"from_attributes": True}


# ==================== SOCIOS ====================
class SocioCreate(BaseModel):
    nombre: str
    dni: Optional[str] = None
    email: Optional[str] = None
    telefono: Optional[str] = None
    fecha_nacimiento: Optional[date] = None
    contacto_emergencia: Optional[str] = None
    tel_emergencia: Optional[str] = None
    fecha_alta: Optional[date] = None
    origen: Optional[str] = None
    notas: Optional[str] = None

class SocioUpdate(BaseModel):
    nombre: Optional[str] = None
    dni: Optional[str] = None
    email: Optional[str] = None
    telefono: Optional[str] = None
    fecha_nacimiento: Optional[date] = None
    contacto_emergencia: Optional[str] = None
    tel_emergencia: Optional[str] = None
    origen: Optional[str] = None
    notas: Optional[str] = None

class SocioResponse(BaseModel):
    id: UUID
    nombre: str
    dni: Optional[str]
    email: Optional[str]
    telefono: Optional[str]
    fecha_nacimiento: Optional[date]
    fecha_alta: date
    fecha_baja: Optional[date]
    origen: Optional[str]
    activo: bool
    created_at: datetime
    model_config = {"from_attributes": True}

class SocioListResponse(BaseModel):
    items: List[SocioResponse]
    total: int
    page: int
    pages: int


# ==================== PLANES ====================
class PlanCreate(BaseModel):
    nombre: str
    descripcion: Optional[str] = None
    precio: Decimal = Field(gt=0)
    duracion_dias: int = Field(default=30, ge=1)
    incluye_clases: bool = False
    incluye_pt: bool = False
    max_asistencias_semana: Optional[int] = None

class PlanResponse(BaseModel):
    id: UUID
    nombre: str
    descripcion: Optional[str]
    precio: Decimal
    duracion_dias: int
    incluye_clases: bool
    incluye_pt: bool
    max_asistencias_semana: Optional[int]
    activo: bool
    model_config = {"from_attributes": True}


# ==================== MEMBRESÍAS ====================
class MembresiaCreate(BaseModel):
    socio_id: UUID
    plan_id: UUID
    fecha_inicio: date
    precio_pactado: Optional[Decimal] = Field(default=None, gt=0)
    renovacion_auto: bool = False

class MembresiaResponse(BaseModel):
    id: UUID
    socio_id: UUID
    plan_id: UUID
    fecha_inicio: date
    fecha_fin: date
    estado: str
    precio_pactado: Decimal
    renovacion_auto: bool
    plan: Optional[PlanResponse] = None
    model_config = {"from_attributes": True}


# ==================== ASISTENCIAS ====================
class AsistenciaCreate(BaseModel):
    socio_id: UUID
    tipo: TipoAsistencia = "musculacion"
    clase_id: Optional[UUID] = None
    metodo_checkin: Literal["manual", "qr", "huella", "importado"] = "manual"

    @model_validator(mode="after")
    def _clase_requerida(self):
        if self.tipo == "clase" and not self.clase_id:
            raise ValueError("Para una asistencia de tipo 'clase' se debe indicar clase_id")
        return self

class AsistenciaResponse(BaseModel):
    id: UUID
    socio_id: UUID
    fecha_hora: datetime
    tipo: str
    clase_id: Optional[UUID]
    metodo_checkin: str
    model_config = {"from_attributes": True}


# ==================== PAGOS ====================
class PagoCreate(BaseModel):
    socio_id: UUID
    membresia_id: Optional[UUID] = None
    monto: Decimal = Field(gt=0)
    fecha_vencimiento: date
    estado: EstadoPago = "pendiente"
    fecha_pago: Optional[date] = None
    metodo_pago: Optional[MetodoPago] = None
    concepto: Optional[str] = None

class PagoUpdate(BaseModel):
    estado: Optional[EstadoPago] = None
    fecha_pago: Optional[date] = None
    metodo_pago: Optional[MetodoPago] = None
    comprobante: Optional[str] = None

class PagoResponse(BaseModel):
    id: UUID
    socio_id: UUID
    membresia_id: Optional[UUID]
    monto: Decimal
    fecha_pago: Optional[date]
    fecha_vencimiento: date
    estado: str
    metodo_pago: Optional[str]
    concepto: Optional[str]
    created_at: datetime
    model_config = {"from_attributes": True}


# ==================== CLASES ====================
class ClaseCreate(BaseModel):
    nombre: str
    instructor_id: Optional[UUID] = None
    dia_semana: int = Field(ge=0, le=6)
    hora_inicio: time
    hora_fin: time
    capacidad: int = Field(ge=1)

    @model_validator(mode="after")
    def _horario_valido(self):
        if self.hora_fin <= self.hora_inicio:
            raise ValueError("La hora de fin debe ser posterior a la hora de inicio")
        return self

class ClaseResponse(BaseModel):
    id: UUID
    nombre: str
    instructor_id: Optional[UUID]
    dia_semana: int
    hora_inicio: time
    hora_fin: time
    capacidad: int
    activa: bool
    model_config = {"from_attributes": True}


# ==================== RESERVAS ====================
class ReservaCreate(BaseModel):
    socio_id: UUID
    clase_id: UUID
    fecha: date

class ReservaResponse(BaseModel):
    id: UUID
    socio_id: UUID
    clase_id: UUID
    fecha: date
    estado: str
    model_config = {"from_attributes": True}


# ==================== GASTOS ====================
class GastoCreate(BaseModel):
    concepto: str
    categoria: Literal["alquiler", "sueldos", "servicios", "equipamiento", "limpieza", "marketing", "otros"]
    monto: Decimal = Field(gt=0)
    fecha: date
    recurrente: bool = False

class GastoResponse(BaseModel):
    id: UUID
    concepto: str
    categoria: str
    monto: Decimal
    fecha: date
    recurrente: bool
    model_config = {"from_attributes": True}


# ==================== CONFIGURACIÓN ====================
class ConfiguracionResponse(BaseModel):
    id: UUID
    clave: str
    valor: str
    descripcion: Optional[str]
    categoria: str
    model_config = {"from_attributes": True}

class ConfiguracionUpdate(BaseModel):
    valor: str
    descripcion: Optional[str] = None
    categoria: Optional[Literal["gimnasio", "scoring"]] = None


# ==================== NOTIFICACIONES ====================
class NotificacionCreate(BaseModel):
    socio_id: Optional[UUID] = None
    telefono: str = Field(min_length=6, max_length=30)
    plantilla: str = Field(max_length=50)
    motivo: Optional[str] = Field(default=None, max_length=100)
    mensaje: str = Field(min_length=1)
    estado: Literal["enviado", "entregado", "fallido"]
    twilio_sid: Optional[str] = Field(default=None, max_length=64)
    error: Optional[str] = Field(default=None, max_length=500)

class NotificacionResponse(BaseModel):
    id: UUID
    socio_id: Optional[UUID]
    telefono: str
    plantilla: str
    motivo: Optional[str]
    mensaje: str
    estado: str
    twilio_sid: Optional[str]
    error: Optional[str]
    enviado_por: Optional[UUID]
    created_at: datetime
    model_config = {"from_attributes": True}

