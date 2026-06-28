"""Router de ejercicios y rutinas con video."""
from uuid import UUID
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, or_
from sqlalchemy.orm import selectinload
from app.database import get_db
from app.models import Ejercicio, PlanEjercicio, Usuario
from app.auth import get_current_user, require_roles
from pydantic import BaseModel

router = APIRouter()


class EjercicioCreate(BaseModel):
    nombre: str
    grupo_muscular: str
    descripcion: Optional[str] = None
    video_url: Optional[str] = None
    video_archivo: Optional[str] = None
    imagen_url: Optional[str] = None
    dificultad: str = "intermedio"
    equipamiento: Optional[str] = None

class EjercicioResponse(BaseModel):
    id: UUID
    nombre: str
    grupo_muscular: str
    descripcion: Optional[str]
    video_url: Optional[str]
    video_archivo: Optional[str]
    imagen_url: Optional[str]
    dificultad: str
    equipamiento: Optional[str]
    activo: bool
    model_config = {"from_attributes": True}

class RutinaItemCreate(BaseModel):
    plan_id: UUID
    ejercicio_id: UUID
    dia: str
    series: int = 3
    repeticiones: str = "12"
    descanso_seg: int = 60
    orden: int = 0
    notas: Optional[str] = None

class RutinaItemResponse(BaseModel):
    id: UUID
    dia: str
    series: int
    repeticiones: str
    descanso_seg: int
    orden: int
    notas: Optional[str]
    ejercicio: Optional[EjercicioResponse] = None
    model_config = {"from_attributes": True}


@router.get("", response_model=List[EjercicioResponse])
async def list_ejercicios(
    search: str = Query(None),
    grupo: str = Query(None),
    db: AsyncSession = Depends(get_db),
    user: Usuario = Depends(get_current_user),
):
    q = select(Ejercicio).where(Ejercicio.activo == True)
    if search:
        q = q.where(or_(
            Ejercicio.nombre.ilike(f"%{search}%"),
            Ejercicio.grupo_muscular.ilike(f"%{search}%"),
        ))
    if grupo:
        q = q.where(Ejercicio.grupo_muscular == grupo)
    q = q.order_by(Ejercicio.grupo_muscular, Ejercicio.nombre)
    result = await db.execute(q)
    return [EjercicioResponse.model_validate(e) for e in result.scalars().all()]


@router.post("", response_model=EjercicioResponse, status_code=201)
async def create_ejercicio(
    data: EjercicioCreate,
    db: AsyncSession = Depends(get_db),
    user: Usuario = Depends(require_roles("admin", "entrenador")),
):
    ej = Ejercicio(**data.model_dump(exclude_none=True))
    db.add(ej)
    await db.flush()
    return EjercicioResponse.model_validate(ej)


@router.post("/rutina", response_model=RutinaItemResponse, status_code=201)
async def add_to_rutina(
    data: RutinaItemCreate,
    db: AsyncSession = Depends(get_db),
    user: Usuario = Depends(require_roles("admin", "entrenador")),
):
    item = PlanEjercicio(**data.model_dump(exclude_none=True))
    db.add(item)
    await db.flush()

    # Reload with ejercicio
    result = await db.execute(
        select(PlanEjercicio).where(PlanEjercicio.id == item.id).options(selectinload(PlanEjercicio.ejercicio))
    )
    loaded = result.scalar_one()
    return RutinaItemResponse.model_validate(loaded)


@router.get("/rutina/{plan_id}", response_model=List[RutinaItemResponse])
async def get_rutina(
    plan_id: UUID,
    db: AsyncSession = Depends(get_db),
    user: Usuario = Depends(get_current_user),
):
    result = await db.execute(
        select(PlanEjercicio)
        .where(PlanEjercicio.plan_id == plan_id)
        .options(selectinload(PlanEjercicio.ejercicio))
        .order_by(PlanEjercicio.dia, PlanEjercicio.orden)
    )
    return [RutinaItemResponse.model_validate(item) for item in result.scalars().all()]
