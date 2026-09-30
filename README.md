# Benefit — Sistema de gestión y analítica predictiva

**Trabajo Final de Grado · Ingeniería en Software · Universidad Siglo 21**

Autor: Facundo Emmanuel Montenegro · Legajo SOF02624 · Córdoba, junio 2026

---

## Qué es Benefit

Benefit es un sistema integral de gestión para el gimnasio Benefit Centro de Entrenamiento (Barrio Yofre, Córdoba, Argentina). Combina la gestión operativa diaria (socios, membresías, pagos, clases, reservas, ejercicios, rutinas y asistencias) con una capa de analítica predictiva que calcula **18 KPIs en 4 dimensiones** y un **scoring de riesgo de deserción** por socio, cuyas alertas se gestionan desde el módulo Semáforo y se comunican por WhatsApp (Twilio) con historial.

## Arquitectura

```
  Navegador web
       │
  ┌────▼─────┐  HTTP + JWT  ┌──────────┐
  │Streamlit │─────────────▶│ FastAPI  │
  │Dashboard │              │ API REST │
  └────┬─────┘              └────┬─────┘
       │                         │
       │                    ┌────▼──────┐
       │                    │PostgreSQL │  ← base transaccional (OLTP)
       │                    └────┬──────┘
       │                         │ ETL diario (KPIs + scoring)
       │  solo lectura      ┌────▼──────┐
       └───────────────────▶│  DuckDB   │  ← data warehouse (OLAP)
                            └───────────┘
  Semáforo (alertas) ──▶ Notificaciones ──▶ Twilio API (WhatsApp) ──▶ historial en PostgreSQL
  Cierre diario ──▶ pg_dump ──▶ equipo de recepción ──▶ copia por red a la notebook administrativa
```

## Stack tecnológico

| Componente         | Tecnología                     |
|--------------------|--------------------------------|
| Backend API        | Python 3.12 + FastAPI 0.115    |
| ORM                | SQLAlchemy 2.x (async)         |
| BD transaccional   | PostgreSQL 16                  |
| Autenticación      | JWT + bcrypt (4 roles)         |
| Validación         | Pydantic 2                     |
| Pipeline ETL       | Pandas 2.2                     |
| Data warehouse     | DuckDB 1.1                     |
| Dashboard          | Streamlit 1.38                 |
| Notificaciones     | Twilio API (WhatsApp)          |
| Control de versión | Git + GitHub                   |

## Estructura del repositorio

```
backend/app/               API REST: models, schemas, routers, auth, config
dashboard/                 app.py (login, menú por rol) + modules/ (una pantalla por módulo)
etl/pipeline/main.py       ETL: vigencia, extracción, features, scoring, KPIs, carga en DuckDB
etl/tests/                 Tests automatizados del scoring de deserción
scripts/seed.py            Datos de demostración
scripts/backup.py          Respaldo diario con rotación
scripts/cierre_diario.bat  Tarea programada: ETL + respaldo
```

## Requisitos previos

- Windows 10/11 (los comandos están en PowerShell)
- Python 3.12
- PostgreSQL 16 corriendo en `localhost:5432`
- Git

## 1. Instalación

```powershell
git clone https://github.com/fmontenegro1/TFG-Benefit.git
cd TFG-Benefit

python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend/requirements.txt -r dashboard/requirements.txt -r etl/requirements.txt
```

Crear la base de datos:

```powershell
& "C:\Program Files\PostgreSQL\16\bin\psql.exe" -U postgres -c "CREATE DATABASE benefit;"
```

## 2. Configuración

Copiar el archivo de ejemplo y completarlo:

```powershell
Copy-Item .env.example .env
notepad .env
```

| Variable | Descripción |
|---|---|
| `DATABASE_URL` / `DATABASE_URL_SYNC` | Conexión a PostgreSQL (usuario y clave de la instalación local) |
| `JWT_SECRET` | Clave de firma de los tokens. Generarla con `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `DUCKDB_PATH` | Ruta del warehouse (por defecto `etl/warehouse.duckdb`) |
| `API_URL` | URL de la API para el dashboard |
| `TWILIO_*` | Credenciales de Twilio (solo para enviar notificaciones) |
| `PG_DUMP_PATH`, `BACKUP_DIR`, `BACKUP_DIR_RED`, `BACKUP_RETENCION` | Respaldo diario |

El `.env` se lee desde la raíz del repositorio en el backend, el dashboard, el ETL y los scripts. **No se sube al repositorio** (está en `.gitignore`) y el código no contiene credenciales por defecto.

## 3. Datos de demostración (una sola vez)

```powershell
python scripts/seed.py
```

Crea un usuario por rol, 4 planes, 5 clases, 25 socios con membresías, pagos y asistencias, reservas de clases, ejercicios con video y la rutina del plan Musculación. Las fechas se generan relativas al día de ejecución.

## 4. Ejecución

Terminal 1 — API:

```powershell
cd backend
uvicorn app.main:app --reload --port 8000
```

Terminal 2 — Dashboard:

```powershell
cd dashboard
streamlit run app.py
```

Terminal 3 — ETL (en producción se ejecuta automáticamente todos los días, ver sección 7):

```powershell
cd etl
python -m pipeline.main
```

| Servicio        | URL                           |
|-----------------|-------------------------------|
| Dashboard       | http://localhost:8501         |
| API (Swagger)   | http://localhost:8000/docs    |

### Credenciales de demostración

| Rol           | Email                   | Contraseña     |
|---------------|-------------------------|----------------|
| Administrador | admin@benefit.com       | Admin2026!     |
| Recepcionista | recepcion@benefit.com   | Recep2026!     |
| Entrenador    | trainer@benefit.com     | Trainer2026!   |
| Socio         | martin@mail.com         | Socio2026!     |

Son credenciales de un entorno local de demostración: cambiarlas desde el módulo Usuarios antes de cargar datos reales.

## 5. Seguridad

1. **Autenticación** por email único (restricción `UNIQUE` en la tabla `usuarios`).
2. **Contraseñas** de mínimo 8 caracteres (se admiten letras, números y caracteres especiales, sin restricción de repetición).
3. **Hashing con bcrypt**: nunca se almacena la contraseña en texto plano.
4. **JWT con expiración** (8 horas) firmado con `JWT_SECRET`.
5. **4 roles con permisos diferenciados**, controlados en cada endpoint con `require_roles`:

| Rol | Acceso |
|---|---|
| Administrador | Todo: gestión, usuarios, configuración, analítica, notificaciones |
| Recepcionista | Socios, membresías y pagos, check-in, clases y reservas, notificaciones |
| Entrenador | Socios, clases y reservas, ejercicios y rutinas |
| Socio | Solo su rutina, sus membresías y sus reservas |

Todos los datos de entrada se validan con esquemas **Pydantic** (tipos, rangos y valores permitidos) antes de llegar a la base.

## 6. Analítica

### Scoring de deserción (`score_churn` en `etl/pipeline/main.py`)

Modelo de reglas ponderadas: parte de un puntaje base de **50** y ajusta según seis factores.

| Factor | Condición | Puntos |
|---|---|---|
| Días sin asistir | > 21 / > 14 / > 7 / ≤ 2 | +28 / +20 / +10 / −12 |
| Días para el vencimiento | 0 (vencida) / ≤ 3 / ≤ 7 / > 20 | +15 / +10 / +5 / −5 |
| Tendencia de visitas (semana actual vs anterior) | < −50 % / > +30 % | +12 / −8 |
| Deuda pendiente | sí | +10 |
| Asistencia a clases reservadas | ratio < 30 % (solo si reservó) | +8 |
| Antigüedad | < 2 meses / > 12 meses | +8 / −5 |

El resultado se acota a 0–100. Niveles: **alto > 70**, **medio 41–70**, **bajo ≤ 40**. Cada nivel genera una acción sugerida que se muestra en el Semáforo. Los pesos se ajustan desde el módulo Configuración.

Tests automatizados (6):

```powershell
cd etl
python -m pytest tests -v
```

### KPIs (18 indicadores en 4 dimensiones)

- **Retención:** tasa de churn, socios en riesgo, días sin asistir promedio, LTV, tasa de retención.
- **Capacidad:** ocupación por hora, pico de demanda, capacidad ociosa, ratio asistencia/activos.
- **Financieros:** MRR, ticket promedio, morosidad, margen operativo, ingresos en riesgo.
- **Servicios:** asistencia por clase, ocupación por clase, retención por plan, costo por socio activo.

### Etapas del pipeline ETL

0. Actualización de estados (vigencia automática): membresías con fecha de fin pasada → `vencida`; pagos pendientes vencidos → `vencido`.
1. Extracción desde PostgreSQL.
2. Validación.
3. Transformación: features por socio, en hora local de Córdoba.
4. Scoring de deserción.
5. Acciones sugeridas.
6. Carga en DuckDB.

## 7. Cierre diario: ETL y respaldo

`scripts/cierre_diario.bat` ejecuta el ETL y luego el respaldo. Para programarlo todos los días a las 23:00 en el equipo de recepción (PowerShell como administrador, desde la raíz del repo):

```powershell
schtasks /Create /TN "Benefit - Cierre diario" /SC DAILY /ST 23:00 /TR "`"$PWD\scripts\cierre_diario.bat`""
```

El respaldo (`scripts/backup.py`):

1. Genera un `pg_dump` (formato custom) en `BACKUP_DIR`, en el equipo de recepción.
2. Lo copia por red local a `BACKUP_DIR_RED` (carpeta compartida de la notebook administrativa).
3. Conserva los últimos `BACKUP_RETENCION` respaldos (7) en ambas ubicaciones.
4. Registra cada ejecución en `BACKUP_DIR\backup.log`.

Restaurar un respaldo:

```powershell
& "C:\Program Files\PostgreSQL\16\bin\pg_restore.exe" -U postgres --clean --if-exists -d benefit "C:\Benefit\backups\benefit_AAAA-MM-DD_HHMM.dump"
```

## 8. Endpoints principales

| Método | Ruta                          | Descripción                           |
|--------|-------------------------------|---------------------------------------|
| POST   | /api/auth/login               | Iniciar sesión                        |
| POST   | /api/auth/register            | Crear usuario (admin)                 |
| GET    | /api/socios                   | Listar socios (paginado)              |
| POST   | /api/socios                   | Alta de socio                         |
| DELETE | /api/socios/{id}              | Baja lógica                           |
| GET    | /api/socios/me                | Perfil del socio logueado             |
| POST   | /api/membresias               | Crear membresía (vigencia automática) |
| PATCH  | /api/membresias/{id}/renovar  | Renovar membresía                     |
| POST   | /api/pagos                    | Registrar pago                        |
| PATCH  | /api/pagos/{id}               | Registrar cobro                       |
| POST   | /api/clases                   | Crear clase grupal                    |
| POST   | /api/clases/reservar          | Reservar cupo (valida capacidad)      |
| POST   | /api/asistencias              | Registrar check-in                    |
| GET    | /api/ejercicios               | Catálogo de ejercicios                |
| GET    | /api/ejercicios/rutina/{plan} | Rutina por plan                       |
| POST   | /api/notificaciones           | Registrar un envío en el historial    |
| GET    | /api/notificaciones           | Historial de notificaciones           |

La documentación interactiva completa está en http://localhost:8000/docs.
