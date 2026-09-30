from datetime import datetime, timedelta, timezone
from typing import Optional
from uuid import UUID
from jose import JWTError, jwt
from passlib.context import CryptContext
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.config import get_settings
from app.database import get_db
from app.models import Usuario, Socio

settings = get_settings()
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
# auto_error=False: sin header se responde 401 (no autenticado) en lugar del 403 por defecto
security = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def create_token(user_id: str, rol: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.JWT_EXPIRE_MINUTES)
    payload = {"sub": user_id, "rol": rol, "exp": expire}
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def decode_token(token: str) -> dict:
    try:
        return jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
    except JWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token inválido o expirado")


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: AsyncSession = Depends(get_db),
) -> Usuario:
    if credentials is None:
        raise HTTPException(status_code=401, detail="No autenticado: falta el token")
    payload = decode_token(credentials.credentials)
    try:
        user_id = UUID(payload.get("sub", ""))
    except ValueError:
        raise HTTPException(status_code=401, detail="Token inválido")

    result = await db.execute(select(Usuario).where(Usuario.id == user_id))
    user = result.scalar_one_or_none()
    if not user or not user.activo:
        raise HTTPException(status_code=401, detail="Usuario no encontrado o inactivo")
    return user


def require_roles(*roles: str):
    async def checker(user: Usuario = Depends(get_current_user)):
        if user.rol not in roles:
            raise HTTPException(status_code=403, detail=f"Se requiere rol: {', '.join(roles)}")
        return user
    return checker


# Roles del personal del gimnasio (todo excepto "socio")
STAFF_ROLES = ("admin", "recepcionista", "entrenador")


async def get_socio_de_usuario(user: Usuario, db: AsyncSession) -> Optional[Socio]:
    """Devuelve el socio vinculado a un usuario con rol 'socio'.

    Se busca por la FK socios.usuario_id; si todavía no está vinculado, se busca
    un socio activo con el mismo email y se lo vincula.
    """
    result = await db.execute(select(Socio).where(Socio.usuario_id == user.id))
    socio = result.scalar_one_or_none()
    if socio:
        return socio
    result = await db.execute(
        select(Socio).where(Socio.email.ilike(user.email), Socio.usuario_id.is_(None), Socio.activo == True)
    )
    candidatos = result.scalars().all()
    if len(candidatos) == 1:
        candidatos[0].usuario_id = user.id
        return candidatos[0]
    return None
