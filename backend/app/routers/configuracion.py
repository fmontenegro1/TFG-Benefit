from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.database import get_db
from app.models import Configuracion, Usuario
from app.schemas import ConfiguracionResponse, ConfiguracionUpdate
from app.auth import get_current_user, require_roles

router = APIRouter()


@router.get("", response_model=List[ConfiguracionResponse])
async def list_configuracion(
    db: AsyncSession = Depends(get_db),
    _: Usuario = Depends(get_current_user),
):
    result = await db.execute(
        select(Configuracion).order_by(Configuracion.categoria, Configuracion.clave)
    )
    return [ConfiguracionResponse.model_validate(c) for c in result.scalars().all()]


@router.get("/{clave}", response_model=ConfiguracionResponse)
async def get_configuracion(
    clave: str,
    db: AsyncSession = Depends(get_db),
    _: Usuario = Depends(get_current_user),
):
    result = await db.execute(select(Configuracion).where(Configuracion.clave == clave))
    config = result.scalar_one_or_none()
    if not config:
        raise HTTPException(status_code=404, detail="Configuración no encontrada")
    return ConfiguracionResponse.model_validate(config)


@router.patch("/{clave}", response_model=ConfiguracionResponse)
async def update_configuracion(
    clave: str,
    data: ConfiguracionUpdate,
    db: AsyncSession = Depends(get_db),
    _: Usuario = Depends(require_roles("admin")),
):
    result = await db.execute(select(Configuracion).where(Configuracion.clave == clave))
    config = result.scalar_one_or_none()
    if not config:
        config = Configuracion(
            clave=clave,
            valor=data.valor,
            descripcion=data.descripcion,
            categoria=data.categoria or "gimnasio",
        )
        db.add(config)
    else:
        config.valor = data.valor
        if data.descripcion is not None:
            config.descripcion = data.descripcion
        if data.categoria is not None:
            config.categoria = data.categoria
    return ConfiguracionResponse.model_validate(config)
