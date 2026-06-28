from datetime import date, time, datetime
from decimal import Decimal
from typing import Optional, List
from uuid import UUID
from pydantic import BaseModel, EmailStr, Field


# ==================== AUTH ====================
class LoginRequest(BaseModel):
    email: str
    password: str

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: "UsuarioResponse"

class RegisterRequest(BaseModel):
    email: str
    password: str = Field(min_length=6)
    nombre: str
    rol: str = "recepcionista"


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
    precio: Decimal
    duracion_dias: int = 30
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
    precio_pactado: Optional[Decimal] = None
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
    tipo: str = "musculacion"
    clase_id: Optional[UUID] = None
    metodo_checkin: str = "manual"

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
    monto: Decimal
    fecha_vencimiento: date
    estado: str = "pendiente"
    metodo_pago: Optional[str] = None
    concepto: Optional[str] = None

class PagoUpdate(BaseModel):
    estado: Optional[str] = None
    fecha_pago: Optional[date] = None
    metodo_pago: Optional[str] = None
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
    capacidad: int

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
    categoria: str
    monto: Decimal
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
    categoria: Optional[str] = None

