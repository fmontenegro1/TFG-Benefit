"""
Script de seed: crea usuario admin y datos de demo.
Ejecutar: python scripts/seed.py
"""
import os
import sys
from datetime import date, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

# Add parent to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
from app.database import Base
from app.models import Usuario, Socio, Plan, Membresia, Asistencia, Pago, Clase, Gasto, Configuracion
from app.auth import hash_password

DATABASE_URL = os.getenv("DATABASE_URL_SYNC", "postgresql://postgres:admin@localhost:5432/benefit")

engine = create_engine(DATABASE_URL)
Base.metadata.create_all(engine)


def _seed_configuracion(db):
    """Inserta los parámetros de configuración por defecto si no existen."""
    defaults = [
        # Gimnasio
        ("capacidad_maxima",   "80",   "Aforo máximo del gimnasio (personas simultáneas)", "gimnasio"),
        ("hora_apertura",      "6",    "Hora de apertura del gimnasio (formato 24h)", "gimnasio"),
        ("hora_cierre",        "23",   "Hora de cierre del gimnasio (formato 24h)", "gimnasio"),
        ("umbral_hora_ociosa", "0.30", "Ocupación mínima para considerar una franja horaria como activa (0 a 1)", "gimnasio"),
        ("ventana_dias",       "30",   "Cantidad de días que se analizan para métricas de asistencia y KPIs", "gimnasio"),
        # Scoring
        ("score_base",                "50", "Puntaje de riesgo inicial antes de aplicar los factores", "scoring"),
        ("peso_dias_sin_asistir_21",  "28", "Puntos que se suman al score cuando el socio no asiste hace más de 21 días", "scoring"),
        ("peso_dias_sin_asistir_14",  "20", "Puntos que se suman al score cuando el socio no asiste hace más de 14 días", "scoring"),
        ("peso_dias_sin_asistir_7",   "10", "Puntos que se suman al score cuando el socio no asiste hace más de 7 días", "scoring"),
        ("bonus_asistencia_reciente", "12", "Puntos que se restan del score cuando el socio asistió en los últimos 2 días", "scoring"),
        ("peso_vencimiento_hoy",      "15", "Puntos que se suman al score cuando la membresía ya está vencida", "scoring"),
        ("peso_deuda",                "10", "Puntos que se suman al score cuando el socio tiene deuda pendiente", "scoring"),
        ("umbral_riesgo_alto",        "70", "Score mínimo para clasificar al socio como riesgo alto de deserción", "scoring"),
        ("umbral_riesgo_medio",       "40", "Score mínimo para clasificar al socio como riesgo medio de deserción", "scoring"),
    ]
    claves_existentes = {c.clave for c in db.query(Configuracion).all()}
    nuevos = [
        Configuracion(clave=clave, valor=valor, descripcion=desc, categoria=cat)
        for clave, valor, desc, cat in defaults
        if clave not in claves_existentes
    ]
    if nuevos:
        db.add_all(nuevos)
        db.commit()
        print(f"  {len(nuevos)} parámetros de configuración insertados.")
    else:
        print("  Configuración ya existente, sin cambios.")


def seed():
    with Session(engine) as db:
        # Configuración siempre se verifica (puede faltar aunque el resto ya esté seeded)
        _seed_configuracion(db)

        # Check if already seeded
        if db.query(Usuario).first():
            print("Base ya tiene datos. Saltando seed general.")
            return

        print("Creando datos de seed...")

        # ===== ADMIN USER =====
        admin = Usuario(
            email="admin@benefit.com",
            password_hash=hash_password("admin123"),
            nombre="Administrador",
            rol="admin",
        )
        db.add(admin)

        recep = Usuario(
            email="recepcion@benefit.com",
            password_hash=hash_password("recep123"),
            nombre="María Recepción",
            rol="recepcionista",
        )
        db.add(recep)

        trainer = Usuario(
            email="trainer@benefit.com",
            password_hash=hash_password("trainer123"),
            nombre="Carlos Entrenador",
            rol="entrenador",
        )
        db.add(trainer)

        # ===== PLANES =====
        planes = [
            Plan(nombre="Musculación", precio=Decimal("14000"), duracion_dias=30, incluye_clases=False),
            Plan(nombre="Full (Muscu + Clases)", precio=Decimal("18000"), duracion_dias=30, incluye_clases=True),
            Plan(nombre="Clases grupales", precio=Decimal("12000"), duracion_dias=30, incluye_clases=True),
            Plan(nombre="Premium + PT", precio=Decimal("25000"), duracion_dias=30, incluye_clases=True, incluye_pt=True),
        ]
        db.add_all(planes)
        db.flush()

        # ===== CLASES =====
        clases = [
            Clase(nombre="Spinning", instructor_id=trainer.id, dia_semana=0, hora_inicio=datetime.strptime("08:00", "%H:%M").time(), hora_fin=datetime.strptime("09:00", "%H:%M").time(), capacidad=20),
            Clase(nombre="Funcional", instructor_id=trainer.id, dia_semana=1, hora_inicio=datetime.strptime("18:00", "%H:%M").time(), hora_fin=datetime.strptime("19:00", "%H:%M").time(), capacidad=25),
            Clase(nombre="Yoga", instructor_id=trainer.id, dia_semana=2, hora_inicio=datetime.strptime("10:00", "%H:%M").time(), hora_fin=datetime.strptime("11:00", "%H:%M").time(), capacidad=15),
            Clase(nombre="Boxeo", instructor_id=trainer.id, dia_semana=3, hora_inicio=datetime.strptime("20:00", "%H:%M").time(), hora_fin=datetime.strptime("21:00", "%H:%M").time(), capacidad=18),
            Clase(nombre="CrossFit", instructor_id=trainer.id, dia_semana=4, hora_inicio=datetime.strptime("19:00", "%H:%M").time(), hora_fin=datetime.strptime("20:00", "%H:%M").time(), capacidad=22),
        ]
        db.add_all(clases)

        # ===== GASTOS =====
        gastos = [
            Gasto(concepto="Alquiler local", categoria="alquiler", monto=Decimal("180000"), fecha=date(2026, 3, 1), recurrente=True),
            Gasto(concepto="Sueldos staff", categoria="sueldos", monto=Decimal("120000"), fecha=date(2026, 3, 1), recurrente=True),
            Gasto(concepto="Electricidad", categoria="servicios", monto=Decimal("35000"), fecha=date(2026, 3, 1), recurrente=True),
            Gasto(concepto="Internet", categoria="servicios", monto=Decimal("15000"), fecha=date(2026, 3, 1), recurrente=True),
        ]
        db.add_all(gastos)

        # ===== 25 SOCIOS CON DATOS REALISTAS =====
        import random
        random.seed(42)
        nombres = [
            "Martín López", "Lucía Fernández", "Santiago Ruiz", "Valentina Torres",
            "Mateo García", "Camila Díaz", "Joaquín Morales", "Sol Medina",
            "Tomás Herrera", "Agustina Romero", "Nicolás Castro", "Florencia Sosa",
            "Bruno Giménez", "Milagros Peralta", "Federico Aguirre", "Carolina Vega",
            "Ignacio Molina", "Delfina Rojas", "Lautaro Benítez", "Julieta Cabrera",
            "Emilio Navarro", "Alma Ríos", "Dante Figueroa", "Renata Campos", "Thiago Paz",
        ]

        today = date(2026, 3, 17)
        for i, nombre in enumerate(nombres):
            plan = random.choice(planes)
            alta = today - timedelta(days=random.randint(14, 400))
            socio = Socio(
                nombre=nombre,
                dni=f"{random.randint(30, 45)}{random.randint(100000, 999999)}{random.randint(0,9)}",
                email=f"{nombre.split()[0].lower()}@mail.com",
                telefono=f"11{random.randint(40000000, 69999999)}",
                fecha_nacimiento=date(random.randint(1984, 2006), random.randint(1, 12), random.randint(1, 28)),
                fecha_alta=alta,
                origen=random.choice(["referido", "redes", "calle", "web"]),
            )
            db.add(socio)
            db.flush()

            # Membresía
            membresia = Membresia(
                socio_id=socio.id, plan_id=plan.id,
                fecha_inicio=today - timedelta(days=random.randint(0, 25)),
                fecha_fin=today + timedelta(days=random.randint(1, 30)),
                precio_pactado=plan.precio, estado="activa",
            )
            db.add(membresia)
            db.flush()

            # Pagos
            deuda = random.random() > 0.8
            pago = Pago(
                socio_id=socio.id, membresia_id=membresia.id,
                monto=plan.precio,
                fecha_vencimiento=today - timedelta(days=random.randint(-5, 10)),
                fecha_pago=None if deuda else today - timedelta(days=random.randint(0, 5)),
                estado="pendiente" if deuda else "pagado",
                metodo_pago=random.choice(["efectivo", "transferencia", "mercadopago"]) if not deuda else None,
                concepto="Membresía mensual",
            )
            db.add(pago)

            # Asistencias (últimos 30 días)
            freq = random.choice([0, 1, 2, 3, 4, 5, 8, 12, 16, 20])
            for j in range(freq):
                dia = today - timedelta(days=random.randint(0, 30))
                hora = random.choice([7, 8, 9, 10, 11, 17, 18, 19, 20, 21])
                asist = Asistencia(
                    socio_id=socio.id,
                    fecha_hora=datetime(dia.year, dia.month, dia.day, hora, random.randint(0, 59)),
                    tipo=random.choice(["musculacion", "clase", "musculacion"]),
                    metodo_checkin="manual",
                )
                db.add(asist)

        db.commit()
        print(f"Seed completado: {len(nombres)} socios, {len(planes)} planes, {len(clases)} clases, 3 usuarios")


if __name__ == "__main__":
    seed()
