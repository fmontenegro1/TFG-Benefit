

**Trabajo Final de Grado Ingenieria en Software Universidad Siglo 21**

Autor: Facundo Emmanuel Montenegro  Legajo SOF02624  Cordoba, junio 2026

---

## Que es Benefit

Benefit es un sistema integral de gestión para el gimnasio Benefit Centro de Entrenamiento (Barrio Yofre, Córdoba, Argentina). Combina la gestión operativa diaria (socios, membresías, pagos, clases, ejercicios, asistencias) con una capa de analítica predictiva que calcula 18 KPIs en 4 dimensiones y un scoring de riesgo de deserción por socio.

## Arquitectura

```
  Navegador web
       │
  ┌────▼────┐       ┌──────────┐
  │Streamlit │──────▶│ FastAPI  │
  │Dashboard │       │ API REST │
  └────┬────┘       └────┬─────┘
       │                 │
       │            ┌────▼──────┐
       │            │PostgreSQL │  ← Base transaccional (OLTP)
       │            └────┬──────┘
       │                 │ ETL batch
       │            ┌────▼──────┐
       └───────────▶│  DuckDB   │  ← Data warehouse (OLAP)
                    └───────────┘
       Twilio API ← Notificaciones WhatsApp
```

## Stack tecnológico

| Componente         | Tecnología                     |
|--------------------|--------------------------------|
| Backend API        | Python 3.12 + FastAPI 0.115    |
| ORM                | SQLAlchemy 2.x (async)         |
| BD transaccional   | PostgreSQL 16                  |
| Autenticación      | JWT + bcrypt (4 roles)         |
| Pipeline ETL       | Pandas 2.2                     |
| Data warehouse     | DuckDB 1.1                     |
| Dashboard          | Streamlit 1.38                 |
| Notificaciones     | Twilio API (WhatsApp)          |
| Control de versión | Git + GitHub                   |

## Requisitos previos

- Python 3.12+
- PostgreSQL 16 (corriendo en localhost:5432)
- Git

## Instalación y ejecución

### 1. Clonar y configurar

```bash
git clone <repo-url>
cd benefit
```

Crear la base de datos en PostgreSQL:

```en powershell tipear esto;
& "C:\Program Files\PostgreSQL\16\bin\psql.exe" -U postgres -c "CREATE DATABASE benefit;"
```

Instalar todas las dependencias desde el terminal ejecutando el siguiente comando con Ctrl + ñ:
pip install -r backend/requirements.txt -r dashboard/requirements.txt -r etl/requirements.txt


Configurar las variables de entorno. Se puede crear un archivo `.env` en la raíz o exportarlas:

```bash
export DATABASE_URL="postgresql+asyncpg://postgres:admin@localhost:5432/benefit"
export DATABASE_URL_SYNC="postgresql://postgres:admin@localhost:5432/benefit"
export API_URL="http://localhost:8000"
```

### 2. Instalar dependencias

```bash
pip install -r backend/requirements.txt
pip install -r dashboard/requirements.txt
pip install -r etl/requirements.txt
```

### 3. Levantar el backend (Terminal 1)

```bash
cd backend
uvicorn app.main:app --reload --port 8000
```

### 4. Levantar el dashboard (Terminal 2)

```bash
cd dashboard
streamlit run app.py
```

### 5. Cargar datos de demostración (una sola vez)

```bash
python scripts/seed.py
```

### 6. Ejecutar el pipeline ETL (cuando se quieran actualizar los KPIs)

```bash
cd etl
python -m pipeline.main
```

### El ETL Se ejecuta manual, con un job se puede automatizar el procesamiento, solo las pantallas de analítica y semáforo dependen de DuckDB

## Acceso al sistema

| Servicio        | URL                          |
|-----------------|------------------------------|
| Dashboard       | http://localhost:8501         |
| API (Swagger)   | http://localhost:8000/docs    |

### Credenciales de demostración

| Rol           | Email                     | Contraseña |
|---------------|---------------------------|------------|
| Admin         | admin@benefit.com         | admin123   |
| Recepcionista | recepcion@benefit.com     | recep123   |
| Entrenador    | trainer@benefit.com       | trainer123 |

## Endpoints principales

| Método | Ruta                       | Descripción                    |
|--------|----------------------------|--------------------------------|
| POST   | /api/auth/login            | Iniciar sesión                 |
| GET    | /api/socios                | Listar socios (paginado)       |
| POST   | /api/socios                | Alta de socio                  |
| DELETE | /api/socios/{id}           | Baja lógica                    |
| POST   | /api/membresias            | Crear membresía                |
| POST   | /api/asistencias           | Registrar check-in             |
| POST   | /api/pagos                 | Registrar pago                 |
| POST   | /api/clases                | Crear clase grupal             |
| POST   | /api/clases/reservar       | Reservar cupo                  |
| GET    | /api/ejercicios            | Catálogo de ejercicios         |
| GET    | /api/ejercicios/rutina/{id}| Rutina por plan                |

## KPIs calculados por el ETL (18 indicadores)

**Retención:** tasa de churn, socios en riesgo, días sin asistir promedio, LTV, tasa de retención.

**Capacidad:** ocupación por hora, pico de demanda, capacidad ociosa, ratio asistencia/activos.

**Financieros:** MRR, ticket promedio, morosidad, margen operativo, ingresos en riesgo.

**Servicios:** asistencia por clase, ocupación por clase, retención por plan, costo por socio activo.

## Licencia

Proyecto académico — Trabajo Final de Grado, Ingeniería en Software, Universidad Siglo 21, 2026.
