"""
Script de seed: crea usuarios de los 4 roles, parámetros de configuración y
datos de demostración con fechas relativas al día de ejecución.
Ejecutar desde la raíz del repo: python scripts/seed.py
"""
import os
import random
import sys
import unicodedata
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

ROOT_DIR = Path(__file__).resolve().parents[1]
load_dotenv(ROOT_DIR / ".env")
sys.path.insert(0, str(ROOT_DIR / "backend"))
from app.database import Base
from app.models import (
    Usuario, Socio, Plan, Membresia, Asistencia, Pago, Clase, ReservaClase, Gasto,
    Configuracion, Ejercicio, PlanEjercicio,
)
from app.auth import hash_password

DATABASE_URL = os.getenv("DATABASE_URL_SYNC")
if not DATABASE_URL:
    sys.exit("Falta DATABASE_URL_SYNC en el archivo .env (ver .env.example)")

engine = create_engine(DATABASE_URL)
Base.metadata.create_all(engine)


def _sin_acentos(texto: str) -> str:
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()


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
        ("umbral_riesgo_alto",        "70", "Riesgo alto cuando el score es mayor a este valor", "scoring"),
        ("umbral_riesgo_medio",       "40", "Riesgo medio cuando el score es mayor a este valor (y no supera el umbral alto)", "scoring"),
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
            password_hash=hash_password("Admin2026!"),
            nombre="Administrador",
            rol="admin",
        )
        db.add(admin)

        recep = Usuario(
            email="recepcion@benefit.com",
            password_hash=hash_password("Recep2026!"),
            nombre="María Recepción",
            rol="recepcionista",
        )
        db.add(recep)

        trainer = Usuario(
            email="trainer@benefit.com",
            password_hash=hash_password("Trainer2026!"),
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
        db.flush()

        # Fechas relativas: la demo se ve igual sin importar el día en que se ejecute
        today = date.today()
        inicio_mes = today.replace(day=1)

        # ===== GASTOS =====
        gastos = [
            Gasto(concepto="Alquiler local", categoria="alquiler", monto=Decimal("180000"), fecha=inicio_mes, recurrente=True),
            Gasto(concepto="Sueldos staff", categoria="sueldos", monto=Decimal("120000"), fecha=inicio_mes, recurrente=True),
            Gasto(concepto="Electricidad", categoria="servicios", monto=Decimal("35000"), fecha=inicio_mes, recurrente=True),
            Gasto(concepto="Internet", categoria="servicios", monto=Decimal("15000"), fecha=inicio_mes, recurrente=True),
        ]
        db.add_all(gastos)

        # ===== EJERCICIOS Y RUTINA DEL PLAN MUSCULACIÓN =====
        ejercicios = [
            Ejercicio(nombre="Press de banca plano", grupo_muscular="pecho", dificultad="intermedio",
                      equipamiento="Barra, banco plano", video_url="https://www.youtube.com/watch?v=rT7DgCr-3pg"),
            Ejercicio(nombre="Sentadilla con barra", grupo_muscular="piernas", dificultad="intermedio",
                      equipamiento="Barra, rack", video_url="https://www.youtube.com/watch?v=ultWZbUMPL8"),
            Ejercicio(nombre="Remo con barra", grupo_muscular="espalda", dificultad="intermedio",
                      equipamiento="Barra", video_url="https://www.youtube.com/watch?v=FWJR5Ve8bnQ"),
            Ejercicio(nombre="Plancha abdominal", grupo_muscular="abdominales", dificultad="principiante"),
        ]
        db.add_all(ejercicios)
        db.flush()
        rutina = [
            ("lunes", ejercicios[0], 4, "10"), ("lunes", ejercicios[3], 3, "40 seg"),
            ("miercoles", ejercicios[1], 4, "12"), ("viernes", ejercicios[2], 4, "10"),
        ]
        for orden, (dia, ej, series, reps) in enumerate(rutina):
            db.add(PlanEjercicio(plan_id=planes[0].id, ejercicio_id=ej.id, dia=dia,
                                 series=series, repeticiones=reps, orden=orden))

        # ===== 25 SOCIOS CON DATOS REALISTAS =====
        random.seed(42)
        nombres = [
            "Martín López", "Lucía Fernández", "Santiago Ruiz", "Valentina Torres",
            "Mateo García", "Camila Díaz", "Joaquín Morales", "Sol Medina",
            "Tomás Herrera", "Agustina Romero", "Nicolás Castro", "Florencia Sosa",
            "Bruno Giménez", "Milagros Peralta", "Federico Aguirre", "Carolina Vega",
            "Ignacio Molina", "Delfina Rojas", "Lautaro Benítez", "Julieta Cabrera",
            "Emilio Navarro", "Alma Ríos", "Dante Figueroa", "Renata Campos", "Thiago Paz",
        ]

        socios_creados = []
        for i, nombre in enumerate(nombres):
            plan = planes[0] if i == 0 else random.choice(planes)
            alta = today - timedelta(days=random.randint(14, 400))
            socio = Socio(
                nombre=nombre,
                dni=f"{random.randint(30, 45)}{random.randint(100000, 999999)}{random.randint(0,9)}",
                email=f"{_sin_acentos(nombre.split()[0].lower())}@mail.com",
                telefono=f"351{random.randint(4000000, 6999999)}",
                fecha_nacimiento=date(random.randint(1984, 2006), random.randint(1, 12), random.randint(1, 28)),
                fecha_alta=alta,
                origen=random.choice(["referido", "redes", "calle", "web"]),
            )
            db.add(socio)
            db.flush()
            socios_creados.append((socio, plan))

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

        # ===== RESERVAS DE CLASES (últimas 3 semanas) =====
        con_clases = [s for s, p in socios_creados if p.incluye_clases]
        for semanas in range(1, 4):
            for clase in clases:
                fecha = today - timedelta(days=(today.weekday() - clase.dia_semana) % 7 + 7 * (semanas - 1))
                if fecha >= today:
                    continue
                for socio in random.sample(con_clases, k=min(len(con_clases), 4)):
                    db.add(ReservaClase(socio_id=socio.id, clase_id=clase.id, fecha=fecha,
                                        estado=random.choice(["asistio", "asistio", "no_asistio"])))

        # ===== USUARIO CON ROL SOCIO (vinculado al primer socio) =====
        primer_socio, _ = socios_creados[0]
        usuario_socio = Usuario(
            email=primer_socio.email,
            password_hash=hash_password("Socio2026!"),
            nombre=primer_socio.nombre,
            rol="socio",
        )
        db.add(usuario_socio)
        db.flush()
        primer_socio.usuario_id = usuario_socio.id

        db.commit()
        print(f"Seed completado: {len(nombres)} socios, {len(planes)} planes, {len(clases)} clases, "
              f"{len(ejercicios)} ejercicios, 4 usuarios (uno por rol)")


if __name__ == "__main__":
    seed()
