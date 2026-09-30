"""Historial de notificaciones enviadas por WhatsApp (Twilio)."""
from typing import List, Optional
from uuid import UUID
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.auth import require_roles
from app.database import get_db
from app.models import Notificacion, Usuario
from app.schemas import NotificacionCreate, NotificacionResponse

router = APIRouter()


@router.post("", response_model=NotificacionResponse, status_code=201)
async def registrar_notificacion(
    data: NotificacionCreate,
    db: AsyncSession = Depends(get_db),
    user: Usuario = Depends(require_roles("admin", "recepcionista")),
):
    """Registra en el historial el resultado de un envío (exitoso o fallido)."""
    notif = Notificacion(**data.model_dump(), enviado_por=user.id)
    db.add(notif)
    await db.flush()
    await db.refresh(notif)
    return NotificacionResponse.model_validate(notif)


@router.get("", response_model=List[NotificacionResponse])
async def listar_notificaciones(
    socio_id: Optional[UUID] = None,
    limit: int = Query(100, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
    user: Usuario = Depends(require_roles("admin", "recepcionista")),
):
    q = select(Notificacion)
    if socio_id:
        q = q.where(Notificacion.socio_id == socio_id)
    result = await db.execute(q.order_by(Notificacion.created_at.desc()).limit(limit))
    return [NotificacionResponse.model_validate(n) for n in result.scalars().all()]
