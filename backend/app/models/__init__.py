import uuid
from datetime import date, time, datetime
from decimal import Decimal
from typing import Optional, List
from sqlalchemy import (
    String, Integer, Boolean, Date, Time, DateTime, Numeric, Text,
    ForeignKey, CheckConstraint, UniqueConstraint, Index, func
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import UUID
from app.database import Base, TimestampMixin


# ================================================================
# USUARIOS - Autenticación y roles
# ================================================================
class Usuario(Base, TimestampMixin):
    __tablename__ = "usuarios"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    rol: Mapped[str] = mapped_column(String(20), nullable=False)
    nombre: Mapped[str] = mapped_column(String(100), nullable=False)
    activo: Mapped[bool] = mapped_column(Boolean, default=True)

    # Relationships
    socio: Mapped[Optional["Socio"]] = relationship(back_populates="usuario", uselist=False)

    __table_args__ = (
        CheckConstraint("rol IN ('admin', 'recepcionista', 'entrenador', 'socio')", name="ck_usuario_rol"),
    )


# ================================================================
# SOCIOS - Datos del socio del gimnasio
# ================================================================
class Socio(Base, TimestampMixin):
    __tablename__ = "socios"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    usuario_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("usuarios.id"), unique=True, nullable=True
    )
    nombre: Mapped[str] = mapped_column(String(100), nullable=False)
    dni: Mapped[Optional[str]] = mapped_column(String(20), unique=True)
    email: Mapped[Optional[str]] = mapped_column(String(255))
    telefono: Mapped[Optional[str]] = mapped_column(String(30))
    fecha_nacimiento: Mapped[Optional[date]] = mapped_column(Date)
    contacto_emergencia: Mapped[Optional[str]] = mapped_column(String(100))
    tel_emergencia: Mapped[Optional[str]] = mapped_column(String(30))
    fecha_alta: Mapped[date] = mapped_column(Date, nullable=False, server_default=func.current_date())
    fecha_baja: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    origen: Mapped[Optional[str]] = mapped_column(String(50))
    notas: Mapped[Optional[str]] = mapped_column(Text)
    activo: Mapped[bool] = mapped_column(Boolean, default=True)

    # Relationships
    usuario: Mapped[Optional["Usuario"]] = relationship(back_populates="socio")
    membresias: Mapped[List["Membresia"]] = relationship(back_populates="socio")
    asistencias: Mapped[List["Asistencia"]] = relationship(back_populates="socio")
    pagos: Mapped[List["Pago"]] = relationship(back_populates="socio")
    reservas: Mapped[List["ReservaClase"]] = relationship(back_populates="socio")

    __table_args__ = (
        CheckConstraint("origen IN ('referido', 'redes', 'calle', 'web', 'otro') OR origen IS NULL", name="ck_socio_origen"),
        Index("ix_socios_activo", "activo"),
    )


# ================================================================
# PLANES - Catálogo de membresías
# ================================================================
class Plan(Base, TimestampMixin):
    __tablename__ = "planes"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    nombre: Mapped[str] = mapped_column(String(100), nullable=False)
    descripcion: Mapped[Optional[str]] = mapped_column(Text)
    precio: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    duracion_dias: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    incluye_clases: Mapped[bool] = mapped_column(Boolean, default=False)
    incluye_pt: Mapped[bool] = mapped_column(Boolean, default=False)
    max_asistencias_semana: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    activo: Mapped[bool] = mapped_column(Boolean, default=True)

    # Relationships
    membresias: Mapped[List["Membresia"]] = relationship(back_populates="plan")


# ================================================================
# MEMBRESÍAS - Relación socio-plan con vigencia
# ================================================================
class Membresia(Base, TimestampMixin):
    __tablename__ = "membresias"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    socio_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("socios.id"), nullable=False)
    plan_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("planes.id"), nullable=False)
    fecha_inicio: Mapped[date] = mapped_column(Date, nullable=False)
    fecha_fin: Mapped[date] = mapped_column(Date, nullable=False)
    estado: Mapped[str] = mapped_column(String(20), nullable=False, default="activa")
    precio_pactado: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    renovacion_auto: Mapped[bool] = mapped_column(Boolean, default=False)

    # Relationships
    socio: Mapped["Socio"] = relationship(back_populates="membresias")
    plan: Mapped["Plan"] = relationship(back_populates="membresias")
    pagos: Mapped[List["Pago"]] = relationship(back_populates="membresia")

    __table_args__ = (
        CheckConstraint("estado IN ('activa', 'vencida', 'cancelada', 'congelada')", name="ck_membresia_estado"),
        Index("ix_membresias_socio_estado", "socio_id", "estado"),
    )


# ================================================================
# ASISTENCIAS - Check-ins al gimnasio
# ================================================================
class Asistencia(Base):
    __tablename__ = "asistencias"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    socio_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("socios.id"), nullable=False)
    fecha_hora: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    tipo: Mapped[str] = mapped_column(String(20), nullable=False, default="musculacion")
    clase_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), ForeignKey("clases.id"), nullable=True)
    metodo_checkin: Mapped[str] = mapped_column(String(20), default="manual")

    # Relationships
    socio: Mapped["Socio"] = relationship(back_populates="asistencias")
    clase: Mapped[Optional["Clase"]] = relationship()

    __table_args__ = (
        CheckConstraint("tipo IN ('musculacion', 'clase', 'libre')", name="ck_asistencia_tipo"),
        CheckConstraint("metodo_checkin IN ('manual', 'qr', 'huella', 'importado')", name="ck_asistencia_metodo"),
        Index("ix_asistencias_socio_fecha", "socio_id", "fecha_hora"),
    )


# ================================================================
# PAGOS - Cobros y deudas
# ================================================================
class Pago(Base, TimestampMixin):
    __tablename__ = "pagos"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    socio_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("socios.id"), nullable=False)
    membresia_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), ForeignKey("membresias.id"), nullable=True)
    monto: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    fecha_pago: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    fecha_vencimiento: Mapped[date] = mapped_column(Date, nullable=False)
    estado: Mapped[str] = mapped_column(String(20), nullable=False, default="pendiente")
    metodo_pago: Mapped[Optional[str]] = mapped_column(String(30))
    comprobante: Mapped[Optional[str]] = mapped_column(String(255))
    concepto: Mapped[Optional[str]] = mapped_column(String(200))

    # Relationships
    socio: Mapped["Socio"] = relationship(back_populates="pagos")
    membresia: Mapped[Optional["Membresia"]] = relationship(back_populates="pagos")

    __table_args__ = (
        CheckConstraint("estado IN ('pagado', 'pendiente', 'vencido', 'anulado')", name="ck_pago_estado"),
        CheckConstraint("metodo_pago IN ('efectivo', 'transferencia', 'debito', 'credito', 'mercadopago') OR metodo_pago IS NULL", name="ck_pago_metodo"),
        Index("ix_pagos_socio_estado", "socio_id", "estado"),
    )


# ================================================================
# CLASES - Clases grupales programadas
# ================================================================
class Clase(Base, TimestampMixin):
    __tablename__ = "clases"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    nombre: Mapped[str] = mapped_column(String(100), nullable=False)
    instructor_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), ForeignKey("usuarios.id"), nullable=True)
    dia_semana: Mapped[int] = mapped_column(Integer, nullable=False)
    hora_inicio: Mapped[time] = mapped_column(Time, nullable=False)
    hora_fin: Mapped[time] = mapped_column(Time, nullable=False)
    capacidad: Mapped[int] = mapped_column(Integer, nullable=False)
    activa: Mapped[bool] = mapped_column(Boolean, default=True)

    # Relationships
    instructor: Mapped[Optional["Usuario"]] = relationship()
    reservas: Mapped[List["ReservaClase"]] = relationship(back_populates="clase")

    __table_args__ = (
        CheckConstraint("dia_semana >= 0 AND dia_semana <= 6", name="ck_clase_dia"),
    )


# ================================================================
# RESERVAS DE CLASES - Socios anotados en clases
# ================================================================
class ReservaClase(Base, TimestampMixin):
    __tablename__ = "reservas_clases"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    socio_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("socios.id"), nullable=False)
    clase_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("clases.id"), nullable=False)
    fecha: Mapped[date] = mapped_column(Date, nullable=False)
    estado: Mapped[str] = mapped_column(String(20), nullable=False, default="reservada")

    # Relationships
    socio: Mapped["Socio"] = relationship(back_populates="reservas")
    clase: Mapped["Clase"] = relationship(back_populates="reservas")

    __table_args__ = (
        CheckConstraint("estado IN ('reservada', 'asistio', 'no_asistio', 'cancelada')", name="ck_reserva_estado"),
        UniqueConstraint("socio_id", "clase_id", "fecha", name="uq_reserva_socio_clase_fecha"),
    )


# ================================================================
# GASTOS - Gastos operativos del gimnasio
# ================================================================
class Gasto(Base, TimestampMixin):
    __tablename__ = "gastos"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    concepto: Mapped[str] = mapped_column(String(200), nullable=False)
    categoria: Mapped[str] = mapped_column(String(50), nullable=False)
    monto: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    fecha: Mapped[date] = mapped_column(Date, nullable=False)
    recurrente: Mapped[bool] = mapped_column(Boolean, default=False)

    __table_args__ = (
        CheckConstraint("categoria IN ('alquiler', 'sueldos', 'servicios', 'equipamiento', 'limpieza', 'marketing', 'otros')", name="ck_gasto_categoria"),
    )


# ================================================================
# EJERCICIOS - Catálogo con video demostrativo
# ================================================================
class Ejercicio(Base, TimestampMixin):
    __tablename__ = "ejercicios"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    nombre: Mapped[str] = mapped_column(String(150), nullable=False)
    descripcion: Mapped[Optional[str]] = mapped_column(Text)
    grupo_muscular: Mapped[str] = mapped_column(String(50), nullable=False)
    video_url: Mapped[Optional[str]] = mapped_column(String(500))  # YouTube/link externo
    video_archivo: Mapped[Optional[str]] = mapped_column(String(255))  # Ruta/URL a un archivo de video
    imagen_url: Mapped[Optional[str]] = mapped_column(String(500))
    dificultad: Mapped[str] = mapped_column(String(20), default="intermedio")
    equipamiento: Mapped[Optional[str]] = mapped_column(String(200))
    activo: Mapped[bool] = mapped_column(Boolean, default=True)

    plan_ejercicios: Mapped[List["PlanEjercicio"]] = relationship(back_populates="ejercicio")

    __table_args__ = (
        CheckConstraint("grupo_muscular IN ('pecho','espalda','hombros','biceps','triceps','piernas','gluteos','abdominales','cardio','cuerpo_completo')", name="ck_ejercicio_grupo"),
        CheckConstraint("dificultad IN ('principiante','intermedio','avanzado')", name="ck_ejercicio_dificultad"),
    )


# ================================================================
# RUTINAS - Ejercicios asignados a un plan por día
# ================================================================
class PlanEjercicio(Base, TimestampMixin):
    __tablename__ = "plan_ejercicios"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    plan_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("planes.id"), nullable=False)
    ejercicio_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("ejercicios.id"), nullable=False)
    dia: Mapped[str] = mapped_column(String(20), nullable=False)
    series: Mapped[int] = mapped_column(Integer, default=3)
    repeticiones: Mapped[str] = mapped_column(String(30), default="12")
    descanso_seg: Mapped[int] = mapped_column(Integer, default=60)
    orden: Mapped[int] = mapped_column(Integer, default=0)
    notas: Mapped[Optional[str]] = mapped_column(String(300))

    plan: Mapped["Plan"] = relationship()
    ejercicio: Mapped["Ejercicio"] = relationship(back_populates="plan_ejercicios")

    __table_args__ = (
        CheckConstraint("dia IN ('lunes','martes','miercoles','jueves','viernes','sabado','domingo')", name="ck_planej_dia"),
    )


# ================================================================
# CONFIGURACIÓN — Parámetros ajustables por el admin
# ================================================================
class Configuracion(Base, TimestampMixin):
    __tablename__ = "configuracion"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    clave: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    valor: Mapped[str] = mapped_column(String(255), nullable=False)
    descripcion: Mapped[Optional[str]] = mapped_column(String(500))
    categoria: Mapped[str] = mapped_column(String(20), nullable=False, default="gimnasio")

    __table_args__ = (
        CheckConstraint("categoria IN ('gimnasio', 'scoring')", name="ck_config_categoria"),
    )


# ================================================================
# NOTIFICACIONES — Historial de mensajes enviados por Twilio
# ================================================================
class Notificacion(Base):
    __tablename__ = "notificaciones"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    socio_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), ForeignKey("socios.id"), nullable=True)
    telefono: Mapped[str] = mapped_column(String(30), nullable=False)
    plantilla: Mapped[str] = mapped_column(String(50), nullable=False)
    motivo: Mapped[Optional[str]] = mapped_column(String(100))  # p.ej. "riesgo_alto", "pago_vencido"
    mensaje: Mapped[str] = mapped_column(Text, nullable=False)
    estado: Mapped[str] = mapped_column(String(20), nullable=False)
    twilio_sid: Mapped[Optional[str]] = mapped_column(String(64))
    error: Mapped[Optional[str]] = mapped_column(String(500))
    enviado_por: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), ForeignKey("usuarios.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        CheckConstraint("estado IN ('enviado', 'entregado', 'fallido')", name="ck_notificacion_estado"),
        Index("ix_notificaciones_socio_fecha", "socio_id", "created_at"),
    )
