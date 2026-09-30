"""Planes, Membresias, Asistencias, Pagos, Clases, Gastos routers - compact implementation."""
from uuid import UUID
from datetime import date, timedelta
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload
from app.database import get_db
from app.models import Plan, Membresia, Asistencia, Pago, Clase, ReservaClase, Gasto, Socio, Usuario
from app.schemas import (
    PlanCreate, PlanResponse, MembresiaCreate, MembresiaResponse,
    AsistenciaCreate, AsistenciaResponse, PagoCreate, PagoUpdate, PagoResponse,
    ClaseCreate, ClaseResponse, ReservaCreate, ReservaResponse,
    GastoCreate, GastoResponse,
)
from app.auth import get_current_user, require_roles, get_socio_de_usuario, STAFF_ROLES
from typing import List

# ==================== PLANES ====================
planes_router = APIRouter()

@planes_router.get("", response_model=List[PlanResponse])
async def list_planes(db: AsyncSession = Depends(get_db), user: Usuario = Depends(get_current_user)):
    result = await db.execute(select(Plan).where(Plan.activo == True).order_by(Plan.precio))
    return [PlanResponse.model_validate(p) for p in result.scalars().all()]

@planes_router.post("", response_model=PlanResponse, status_code=201)
async def create_plan(data: PlanCreate, db: AsyncSession = Depends(get_db), user: Usuario = Depends(require_roles("admin"))):
    plan = Plan(**data.model_dump())
    db.add(plan)
    await db.flush()
    return PlanResponse.model_validate(plan)

@planes_router.put("/{plan_id}", response_model=PlanResponse)
async def update_plan(plan_id: UUID, data: PlanCreate, db: AsyncSession = Depends(get_db), user: Usuario = Depends(require_roles("admin"))):
    result = await db.execute(select(Plan).where(Plan.id == plan_id))
    plan = result.scalar_one_or_none()
    if not plan:
        raise HTTPException(404, "Plan no encontrado")
    for k, v in data.model_dump().items():
        setattr(plan, k, v)
    return PlanResponse.model_validate(plan)

# ==================== MEMBRESÍAS ====================
membresias_router = APIRouter()

@membresias_router.get("", response_model=List[MembresiaResponse])
async def list_membresias(socio_id: UUID = None, estado: str = None, db: AsyncSession = Depends(get_db), user: Usuario = Depends(get_current_user)):
    q = select(Membresia).options(selectinload(Membresia.plan))
    if user.rol == "socio":
        # Un socio solo puede consultar sus propias membresías
        socio = await get_socio_de_usuario(user, db)
        if not socio:
            return []
        socio_id = socio.id
    if socio_id:
        q = q.where(Membresia.socio_id == socio_id)
    if estado:
        if estado == "activa":
            # Vigencia automática: una membresía está vigente si su estado es
            # "activa" y su fecha de fin todavía no pasó. El cierre diario (ETL,
            # etapa 0) además persiste estado="vencida" en las que expiraron.
            q = q.where(Membresia.estado == "activa", Membresia.fecha_fin >= date.today())
        elif estado == "vencida":
            q = q.where(
                (Membresia.estado == "vencida")
                | ((Membresia.estado == "activa") & (Membresia.fecha_fin < date.today()))
            )
        else:
            q = q.where(Membresia.estado == estado)
    result = await db.execute(q.order_by(Membresia.fecha_inicio.desc()))
    return [MembresiaResponse.model_validate(m) for m in result.scalars().all()]

@membresias_router.post("", response_model=MembresiaResponse, status_code=201)
async def create_membresia(data: MembresiaCreate, db: AsyncSession = Depends(get_db), user: Usuario = Depends(require_roles("admin", "recepcionista"))):
    plan = (await db.execute(select(Plan).where(Plan.id == data.plan_id))).scalar_one_or_none()
    if not plan:
        raise HTTPException(404, "Plan no encontrado")
    socio = (await db.execute(select(Socio).where(Socio.id == data.socio_id))).scalar_one_or_none()
    if not socio or not socio.activo:
        raise HTTPException(404, "Socio no encontrado o dado de baja")
    membresia = Membresia(
        socio_id=data.socio_id, plan_id=data.plan_id,
        fecha_inicio=data.fecha_inicio,
        fecha_fin=data.fecha_inicio + timedelta(days=plan.duracion_dias),
        precio_pactado=data.precio_pactado or plan.precio,
        renovacion_auto=data.renovacion_auto,
    )
    db.add(membresia)
    await db.flush()
    membresia.plan = plan  # evitar lazy load en async al serializar
    return MembresiaResponse.model_validate(membresia)

@membresias_router.patch("/{id}/renovar", response_model=MembresiaResponse)
async def renovar(id: UUID, db: AsyncSession = Depends(get_db), user: Usuario = Depends(require_roles("admin", "recepcionista"))):
    m = (await db.execute(select(Membresia).where(Membresia.id == id))).scalar_one_or_none()
    if not m:
        raise HTTPException(404)
    if m.estado == "cancelada":
        raise HTTPException(400, "No se puede renovar una membresía cancelada")
    plan = (await db.execute(select(Plan).where(Plan.id == m.plan_id))).scalar_one()
    # Si ya venció, el nuevo período arranca hoy; si sigue vigente, a continuación.
    inicio = max(m.fecha_fin, date.today())
    m.fecha_inicio = inicio
    m.fecha_fin = inicio + timedelta(days=plan.duracion_dias)
    m.estado = "activa"
    m.plan = plan
    return MembresiaResponse.model_validate(m)

@membresias_router.patch("/{id}/cancelar")
async def cancelar(id: UUID, db: AsyncSession = Depends(get_db), user: Usuario = Depends(require_roles("admin", "recepcionista"))):
    m = (await db.execute(select(Membresia).where(Membresia.id == id))).scalar_one_or_none()
    if not m:
        raise HTTPException(404)
    m.estado = "cancelada"
    return {"detail": "Membresía cancelada"}

# ==================== ASISTENCIAS ====================
asistencias_router = APIRouter()

@asistencias_router.post("", response_model=AsistenciaResponse, status_code=201)
async def checkin(data: AsistenciaCreate, db: AsyncSession = Depends(get_db), user: Usuario = Depends(require_roles("admin", "recepcionista", "entrenador"))):
    socio = (await db.execute(select(Socio).where(Socio.id == data.socio_id))).scalar_one_or_none()
    if not socio or not socio.activo:
        raise HTTPException(404, "Socio no encontrado o inactivo")
    asistencia = Asistencia(**data.model_dump())
    db.add(asistencia)
    if data.tipo == "clase" and data.clase_id:
        # Si el socio tenía reserva para esta clase hoy, se marca como asistida.
        # Esto alimenta el ratio de asistencia a clases reservadas del scoring.
        await db.execute(
            update(ReservaClase)
            .where(
                ReservaClase.socio_id == data.socio_id,
                ReservaClase.clase_id == data.clase_id,
                ReservaClase.fecha == date.today(),
                ReservaClase.estado == "reservada",
            )
            .values(estado="asistio")
        )
    await db.flush()
    await db.refresh(asistencia)
    return AsistenciaResponse.model_validate(asistencia)

@asistencias_router.get("", response_model=List[AsistenciaResponse])
async def list_asistencias(
    socio_id: UUID = None, desde: date = None, hasta: date = None,
    limit: int = Query(50, ge=1, le=500),
    db: AsyncSession = Depends(get_db), user: Usuario = Depends(require_roles(*STAFF_ROLES))
):
    q = select(Asistencia)
    if socio_id:
        q = q.where(Asistencia.socio_id == socio_id)
    if desde:
        q = q.where(func.date(Asistencia.fecha_hora) >= desde)
    if hasta:
        q = q.where(func.date(Asistencia.fecha_hora) <= hasta)
    result = await db.execute(q.order_by(Asistencia.fecha_hora.desc()).limit(limit))
    return [AsistenciaResponse.model_validate(a) for a in result.scalars().all()]

# ==================== PAGOS ====================
pagos_router = APIRouter()

@pagos_router.post("", response_model=PagoResponse, status_code=201)
async def create_pago(data: PagoCreate, db: AsyncSession = Depends(get_db), user: Usuario = Depends(require_roles("admin", "recepcionista"))):
    socio = (await db.execute(select(Socio).where(Socio.id == data.socio_id))).scalar_one_or_none()
    if not socio:
        raise HTTPException(404, "Socio no encontrado")
    valores = data.model_dump(exclude_none=True)
    if data.estado == "pagado":
        # Un pago cobrado debe tener fecha (la usa el KPI de ingresos del mes) y método
        valores.setdefault("fecha_pago", date.today())
        if not data.metodo_pago:
            raise HTTPException(422, "Un pago en estado 'pagado' requiere metodo_pago")
    pago = Pago(**valores)
    db.add(pago)
    await db.flush()
    return PagoResponse.model_validate(pago)

@pagos_router.get("", response_model=List[PagoResponse])
async def list_pagos(socio_id: UUID = None, estado: str = None, db: AsyncSession = Depends(get_db), user: Usuario = Depends(require_roles("admin", "recepcionista"))):
    q = select(Pago)
    if socio_id:
        q = q.where(Pago.socio_id == socio_id)
    if estado:
        q = q.where(Pago.estado == estado)
    result = await db.execute(q.order_by(Pago.created_at.desc()).limit(100))
    return [PagoResponse.model_validate(p) for p in result.scalars().all()]

@pagos_router.patch("/{pago_id}", response_model=PagoResponse)
async def update_pago(pago_id: UUID, data: PagoUpdate, db: AsyncSession = Depends(get_db), user: Usuario = Depends(require_roles("admin", "recepcionista"))):
    p = (await db.execute(select(Pago).where(Pago.id == pago_id))).scalar_one_or_none()
    if not p:
        raise HTTPException(404)
    cambios = data.model_dump(exclude_none=True)
    if cambios.get("estado") == "pagado":
        cambios.setdefault("fecha_pago", date.today())
        if not (cambios.get("metodo_pago") or p.metodo_pago):
            raise HTTPException(422, "Un pago en estado 'pagado' requiere metodo_pago")
    for k, v in cambios.items():
        setattr(p, k, v)
    return PagoResponse.model_validate(p)

# ==================== CLASES ====================
clases_router = APIRouter()

@clases_router.get("", response_model=List[ClaseResponse])
async def list_clases(db: AsyncSession = Depends(get_db), user: Usuario = Depends(get_current_user)):
    result = await db.execute(select(Clase).where(Clase.activa == True).order_by(Clase.dia_semana, Clase.hora_inicio))
    return [ClaseResponse.model_validate(c) for c in result.scalars().all()]

@clases_router.post("", response_model=ClaseResponse, status_code=201)
async def create_clase(data: ClaseCreate, db: AsyncSession = Depends(get_db), user: Usuario = Depends(require_roles("admin"))):
    clase = Clase(**data.model_dump())
    db.add(clase)
    await db.flush()
    return ClaseResponse.model_validate(clase)

@clases_router.post("/reservar", response_model=ReservaResponse, status_code=201)
async def reservar_clase(data: ReservaCreate, db: AsyncSession = Depends(get_db), user: Usuario = Depends(get_current_user)):
    if user.rol == "socio":
        # Un socio solo puede reservar para sí mismo
        propio = await get_socio_de_usuario(user, db)
        if not propio or propio.id != data.socio_id:
            raise HTTPException(403, "Solo podés reservar clases a tu nombre")
    socio = (await db.execute(select(Socio).where(Socio.id == data.socio_id))).scalar_one_or_none()
    if not socio or not socio.activo:
        raise HTTPException(404, "Socio no encontrado o dado de baja")
    # FOR UPDATE bloquea la fila de la clase hasta el commit: dos reservas
    # simultáneas no pueden leer el mismo conteo y superar la capacidad.
    clase = (await db.execute(
        select(Clase).where(Clase.id == data.clase_id).with_for_update()
    )).scalar_one_or_none()
    if not clase or not clase.activa:
        raise HTTPException(404, "Clase no encontrada")
    if data.fecha < date.today():
        raise HTTPException(400, "No se puede reservar una clase en una fecha pasada")
    if data.fecha.weekday() != clase.dia_semana:
        raise HTTPException(400, "La fecha elegida no coincide con el día de la clase")
    ya_reservo = (await db.execute(
        select(ReservaClase.id).where(
            ReservaClase.socio_id == data.socio_id,
            ReservaClase.clase_id == data.clase_id,
            ReservaClase.fecha == data.fecha,
        )
    )).scalar_one_or_none()
    if ya_reservo:
        raise HTTPException(400, "El socio ya tiene una reserva para esa clase y fecha")
    count = (await db.execute(
        select(func.count(ReservaClase.id)).where(
            ReservaClase.clase_id == data.clase_id,
            ReservaClase.fecha == data.fecha,
            ReservaClase.estado.in_(["reservada", "asistio"])
        )
    )).scalar()
    if count >= clase.capacidad:
        raise HTTPException(400, "Clase sin cupo disponible")
    reserva = ReservaClase(**data.model_dump())
    db.add(reserva)
    try:
        await db.flush()
    except IntegrityError:
        raise HTTPException(400, "El socio ya tiene una reserva para esa clase y fecha")
    return ReservaResponse.model_validate(reserva)


@clases_router.get("/reservas", response_model=List[ReservaResponse])
async def list_reservas(
    clase_id: UUID = None, fecha: date = None,
    db: AsyncSession = Depends(get_db), user: Usuario = Depends(require_roles(*STAFF_ROLES)),
):
    q = select(ReservaClase)
    if clase_id:
        q = q.where(ReservaClase.clase_id == clase_id)
    if fecha:
        q = q.where(ReservaClase.fecha == fecha)
    result = await db.execute(q.order_by(ReservaClase.fecha.desc()).limit(200))
    return [ReservaResponse.model_validate(r) for r in result.scalars().all()]

# ==================== GASTOS ====================
gastos_router = APIRouter()

@gastos_router.get("", response_model=List[GastoResponse])
async def list_gastos(desde: date = None, hasta: date = None, db: AsyncSession = Depends(get_db), user: Usuario = Depends(require_roles("admin"))):
    q = select(Gasto)
    if desde:
        q = q.where(Gasto.fecha >= desde)
    if hasta:
        q = q.where(Gasto.fecha <= hasta)
    result = await db.execute(q.order_by(Gasto.fecha.desc()).limit(100))
    return [GastoResponse.model_validate(g) for g in result.scalars().all()]

@gastos_router.post("", response_model=GastoResponse, status_code=201)
async def create_gasto(data: GastoCreate, db: AsyncSession = Depends(get_db), user: Usuario = Depends(require_roles("admin"))):
    gasto = Gasto(**data.model_dump())
    db.add(gasto)
    await db.flush()
    return GastoResponse.model_validate(gasto)
