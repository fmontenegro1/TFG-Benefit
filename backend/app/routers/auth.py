from uuid import UUID
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel
from app.database import get_db
from app.models import Usuario
from app.schemas import LoginRequest, TokenResponse, RegisterRequest, UsuarioResponse
from app.auth import hash_password, verify_password, create_token, get_current_user, require_roles


class UsuarioUpdate(BaseModel):
    nombre: Optional[str] = None
    rol: Optional[str] = None
    activo: Optional[bool] = None
    password: Optional[str] = None

router = APIRouter()


@router.post("/login", response_model=TokenResponse)
async def login(req: LoginRequest, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Usuario).where(Usuario.email == req.email))
    user = result.scalar_one_or_none()
    if not user or not verify_password(req.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Credenciales incorrectas")
    if not user.activo:
        raise HTTPException(status_code=403, detail="Usuario desactivado")
    token = create_token(str(user.id), user.rol)
    return TokenResponse(access_token=token, user=UsuarioResponse.model_validate(user))


@router.post("/register", response_model=UsuarioResponse)
async def register(
    req: RegisterRequest,
    db: AsyncSession = Depends(get_db),
    current_user: Usuario = Depends(require_roles("admin"))
):
    existing = await db.execute(select(Usuario).where(Usuario.email == req.email))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Email ya registrado")
    user = Usuario(
        email=req.email,
        password_hash=hash_password(req.password),
        nombre=req.nombre,
        rol=req.rol,
    )
    db.add(user)
    await db.flush()
    return UsuarioResponse.model_validate(user)


@router.get("/me", response_model=UsuarioResponse)
async def me(user: Usuario = Depends(get_current_user)):
    return UsuarioResponse.model_validate(user)


@router.get("/usuarios", response_model=List[UsuarioResponse])
async def list_usuarios(
    db: AsyncSession = Depends(get_db),
    current_user: Usuario = Depends(require_roles("admin")),
):
    result = await db.execute(select(Usuario).order_by(Usuario.nombre))
    return [UsuarioResponse.model_validate(u) for u in result.scalars().all()]


@router.patch("/usuarios/{usuario_id}", response_model=UsuarioResponse)
async def update_usuario(
    usuario_id: UUID,
    data: UsuarioUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: Usuario = Depends(require_roles("admin")),
):
    result = await db.execute(select(Usuario).where(Usuario.id == usuario_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    if current_user.id == usuario_id and data.activo is False:
        raise HTTPException(status_code=400, detail="No podés desactivarte a vos mismo")
    if data.nombre is not None:
        user.nombre = data.nombre
    if data.rol is not None:
        user.rol = data.rol
    if data.activo is not None:
        user.activo = data.activo
    if data.password:
        user.password_hash = hash_password(data.password)
    return UsuarioResponse.model_validate(user)
