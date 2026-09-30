import math
from datetime import date
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, or_
from app.database import get_db
from app.models import Socio, Usuario
from app.schemas import SocioCreate, SocioUpdate, SocioResponse, SocioListResponse
from app.auth import require_roles, get_socio_de_usuario, STAFF_ROLES

router = APIRouter()


@router.get("", response_model=SocioListResponse)
async def list_socios(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=500),
    search: str = Query(None),
    activo: bool = Query(None),
    db: AsyncSession = Depends(get_db),
    user: Usuario = Depends(require_roles(*STAFF_ROLES)),
):
    query = select(Socio)
    count_query = select(func.count(Socio.id))

    if search:
        search_filter = or_(
            Socio.nombre.ilike(f"%{search}%"),
            Socio.dni.ilike(f"%{search}%"),
            Socio.email.ilike(f"%{search}%"),
        )
        query = query.where(search_filter)
        count_query = count_query.where(search_filter)

    if activo is not None:
        query = query.where(Socio.activo == activo)
        count_query = count_query.where(Socio.activo == activo)

    total = (await db.execute(count_query)).scalar()
    query = query.order_by(Socio.nombre).offset((page - 1) * size).limit(size)
    result = await db.execute(query)
    items = [SocioResponse.model_validate(s) for s in result.scalars().all()]

    return SocioListResponse(items=items, total=total, page=page, pages=math.ceil(total / size))


@router.get("/me", response_model=SocioResponse)
async def get_mi_socio(
    db: AsyncSession = Depends(get_db),
    user: Usuario = Depends(require_roles("socio")),
):
    """Perfil de socio del usuario logueado (rol socio)."""
    socio = await get_socio_de_usuario(user, db)
    if not socio:
        raise HTTPException(status_code=404, detail="No hay un socio vinculado a este usuario")
    return SocioResponse.model_validate(socio)


@router.post("", response_model=SocioResponse, status_code=201)
async def create_socio(
    data: SocioCreate,
    db: AsyncSession = Depends(get_db),
    user: Usuario = Depends(require_roles("admin", "recepcionista")),
):
    if data.dni:
        existing = await db.execute(select(Socio).where(Socio.dni == data.dni))
        if existing.scalar_one_or_none():
            raise HTTPException(status_code=400, detail="DNI ya registrado")

    socio = Socio(**data.model_dump(exclude_none=True))
    db.add(socio)
    await db.flush()
    return SocioResponse.model_validate(socio)


@router.get("/{socio_id}", response_model=SocioResponse)
async def get_socio(socio_id: UUID, db: AsyncSession = Depends(get_db), user: Usuario = Depends(require_roles(*STAFF_ROLES))):
    result = await db.execute(select(Socio).where(Socio.id == socio_id))
    socio = result.scalar_one_or_none()
    if not socio:
        raise HTTPException(status_code=404, detail="Socio no encontrado")
    return SocioResponse.model_validate(socio)


@router.put("/{socio_id}", response_model=SocioResponse)
async def update_socio(
    socio_id: UUID, data: SocioUpdate,
    db: AsyncSession = Depends(get_db),
    user: Usuario = Depends(require_roles("admin", "recepcionista")),
):
    result = await db.execute(select(Socio).where(Socio.id == socio_id))
    socio = result.scalar_one_or_none()
    if not socio:
        raise HTTPException(status_code=404, detail="Socio no encontrado")
    if data.dni and data.dni != socio.dni:
        existing = await db.execute(select(Socio).where(Socio.dni == data.dni, Socio.id != socio_id))
        if existing.scalar_one_or_none():
            raise HTTPException(status_code=400, detail="DNI ya registrado")
    for field, value in data.model_dump(exclude_none=True).items():
        setattr(socio, field, value)
    await db.flush()
    return SocioResponse.model_validate(socio)


@router.delete("/{socio_id}")
async def delete_socio(
    socio_id: UUID, db: AsyncSession = Depends(get_db),
    user: Usuario = Depends(require_roles("admin")),
):
    result = await db.execute(select(Socio).where(Socio.id == socio_id))
    socio = result.scalar_one_or_none()
    if not socio:
        raise HTTPException(status_code=404, detail="Socio no encontrado")
    # Baja lógica: se conserva el registro (historial de pagos, asistencias y
    # scoring) y se marca como inactivo con su fecha de baja.
    socio.activo = False
    socio.fecha_baja = date.today()
    return {"detail": "Socio dado de baja"}
