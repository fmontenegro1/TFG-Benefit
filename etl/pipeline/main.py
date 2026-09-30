"""
Benefit ETL Pipeline
Extrae de PostgreSQL (transaccional) -> Transforma -> Carga en DuckDB (analítico)

18 KPIs implementados con fórmulas exactas:
  7.1 Retención: churn, socios en riesgo, días sin asistir, LTV, retención
  7.2 Capacidad: ocupación/hora, pico demanda, capacidad ociosa, ratio asist/activos
  7.3 Financieros: MRR, ticket promedio, morosidad, margen operativo, ingresos en riesgo
  7.4 Servicios: asistencia/clase, ocupación/clase, retención/membresía, costo/socio activo
"""

import os, logging
from datetime import date, timedelta
from pathlib import Path
import pandas as pd
import duckdb
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("benefit.etl")

ROOT_DIR = Path(__file__).resolve().parents[2]
load_dotenv(ROOT_DIR / ".env")

DATABASE_URL = os.getenv("DATABASE_URL_SYNC")  # obligatoria, se define en .env
# Ruta del warehouse: relativa a la raíz del repo si no es absoluta
DUCKDB_PATH = str((ROOT_DIR / os.getenv("DUCKDB_PATH", "etl/warehouse.duckdb")).resolve())
# Zona horaria del gimnasio: las horas pico y los "días sin asistir" se calculan en hora local
TZ_LOCAL = "America/Argentina/Cordoba"
GYM_CONFIG = {
    "capacidad_maxima":    80,
    "hora_apertura":        6,
    "hora_cierre":         23,
    "umbral_hora_ociosa": 0.30,
    "ventana_dias":        30,
}

SCORING_CONFIG = {
    "score_base": 50,

    # Días de inactividad → penalización/bonificación
    "inactividad": {
        "muy_alta": {"umbral": 21, "puntos": 28},
        "alta":     {"umbral": 14, "puntos": 20},
        "media":    {"umbral":  7, "puntos": 10},
        "baja":     {"umbral":  2, "bonus":  12},   # ≤ umbral → bonificación
    },

    # Días para vencimiento de membresía → penalización/bonificación
    "vencimiento": {
        "vencida":  {"puntos": 15},                 # == 0 días
        "critica":  {"umbral":  3, "puntos": 10},
        "proxima":  {"umbral":  7, "puntos":  5},
        "lejana":   {"umbral": 20, "bonus":   5},   # > umbral → bonificación
    },

    # Tendencia de visitas semana actual vs semana anterior
    "tendencia": {
        "negativa": {"umbral": -0.5, "puntos": 12},
        "positiva": {"umbral":  0.3, "bonus":   8},
    },

    # Deuda pendiente
    "deuda": {"puntos": 10},

    # Ratio de asistencia a clases reservadas
    "ratio_clases": {"umbral": 0.3, "puntos": 8},

    # Antigüedad como socio (meses)
    "antiguedad": {
        "nuevo":    {"umbral":  2, "puntos": 8},
        "veterano": {"umbral": 12, "bonus":  5},
    },

    # Umbrales de clasificación de nivel de riesgo
    "nivel_riesgo": {"alto": 70, "medio": 40},
}

RECOMENDACIONES_TEMPLATES = {
    # Riesgo alto — inactividad
    "urgente_inactividad":       "URGENTE: {nombre} no asiste hace {dias} días. Contactar ofreciendo clase gratuita.",
    "alerta_inactividad":        "ALERTA: {nombre} sin asistir {dias} días. Enviar mensaje personalizado.",
    # Riesgo alto — deuda + vencimiento combinados
    "critico_deuda_vencimiento": "CRITICO: {nombre} con deuda y membresía vence en {dias_vencimiento} días. Ofrecer plan de pago.",
    # Riesgo alto — vencimiento próximo
    "urgente_vencimiento":       "URGENTE: Membresía de {nombre} vence en {dias_vencimiento} días. Llamar para renovación.",
    # Riesgo alto — señales genéricas de abandono
    "alerta_abandono":           "ALERTA: {nombre} con señales de abandono. Agendar seguimiento.",
    # Riesgo medio
    "monitorear_inactividad":    "MONITOREAR: {nombre} sin asistir {dias} días. Enviar recordatorio.",
    "seguimiento_desenganche":   "SEGUIMIENTO: {nombre} con leve desenganche. Monitorear.",
    # Riesgo bajo
    "ok_activo":                 "OK: {nombre} activo. Candidato para referidos.",
}


def to_local(val):
    """Convierte una fecha/timestamp a la hora local del gimnasio (timezone-aware)."""
    if val is None:
        return pd.Timestamp.now(tz=TZ_LOCAL)
    ts = pd.to_datetime(val)
    if ts.tzinfo is None:
        return ts.tz_localize(TZ_LOCAL)
    return ts.tz_convert(TZ_LOCAL)


def series_to_local(series):
    """Convierte una serie de fechas a la hora local del gimnasio."""
    s = pd.to_datetime(series, errors="coerce", utc=False)
    if s.dt.tz is None:
        return s.dt.tz_localize(TZ_LOCAL)
    return s.dt.tz_convert(TZ_LOCAL)


def now_local():
    return pd.Timestamp.now(tz=TZ_LOCAL)


def actualizar_estados(engine):
    """Etapa 0 — cierre diario en PostgreSQL.

    Persiste la vigencia automática: las membresías activas cuya fecha de fin ya
    pasó pasan a "vencida" y los pagos pendientes con vencimiento pasado pasan a
    "vencido". Es la única escritura del pipeline sobre la base transaccional.
    """
    logger.info("ETAPA 0 — ACTUALIZACIÓN DE ESTADOS (vigencia)")
    with engine.begin() as conn:
        m = conn.execute(text(
            "UPDATE membresias SET estado = 'vencida' "
            "WHERE estado = 'activa' AND fecha_fin < CURRENT_DATE"
        )).rowcount
        p = conn.execute(text(
            "UPDATE pagos SET estado = 'vencido' "
            "WHERE estado = 'pendiente' AND fecha_vencimiento < CURRENT_DATE"
        )).rowcount
    logger.info(f"  membresías vencidas: {m} | pagos vencidos: {p}")


def extract(engine):
    logger.info("ETAPA 1 — EXTRACT")
    tables = {}
    queries = {
        "socios": "SELECT * FROM socios",
        "socios_activos": "SELECT * FROM socios WHERE activo = true AND fecha_baja IS NULL",
        "membresias": "SELECT * FROM membresias",
        "membresias_activas": "SELECT * FROM membresias WHERE estado = 'activa'",
        "asistencias": "SELECT * FROM asistencias",
        "pagos": "SELECT * FROM pagos",
        "clases": "SELECT * FROM clases WHERE activa = true",
        "reservas_clases": "SELECT * FROM reservas_clases",
        "gastos": "SELECT * FROM gastos",
        "planes": "SELECT * FROM planes WHERE activo = true",
        "bajas_mes": "SELECT * FROM socios WHERE fecha_baja IS NOT NULL AND fecha_baja >= DATE_TRUNC('month', CURRENT_DATE)",
        "socios_inicio_mes": "SELECT * FROM socios WHERE fecha_alta < DATE_TRUNC('month', CURRENT_DATE) AND (fecha_baja IS NULL OR fecha_baja >= DATE_TRUNC('month', CURRENT_DATE))",
    }
    for name, q in queries.items():
        try:
            tables[name] = pd.read_sql(q, engine)
            logger.info(f"  {name}: {len(tables[name])} registros")
        except Exception as e:
            logger.warning(f"  {name}: {e}")
            tables[name] = pd.DataFrame()
    return tables


def validate(tables):
    logger.info("ETAPA 2 — VALIDATE")
    socios = tables.get("socios_activos", pd.DataFrame())
    if socios.empty:
        logger.error("  CRITICAL: Sin socios activos")
        return False
    nulls = socios["nombre"].isna().sum()
    if nulls:
        logger.warning(f"  {nulls} socios sin nombre")
    return True


def transform(tables):
    logger.info("ETAPA 3 — TRANSFORM (feature engineering)")
    socios = tables["socios_activos"].copy()
    asistencias = tables.get("asistencias", pd.DataFrame())
    pagos = tables.get("pagos", pd.DataFrame())
    membresias = tables.get("membresias", pd.DataFrame())
    reservas = tables.get("reservas_clases", pd.DataFrame())
    today = now_local()
    features = []

    for _, socio in socios.iterrows():
        sid = socio["id"]
        f = {"socio_id": sid, "socio_nombre": socio.get("nombre", ""), "fecha_calculo": date.today()}

        # Antigüedad
        fecha_alta = to_local(socio.get("fecha_alta"))
        f["dias_como_socio"] = max(1, (today.normalize() - fecha_alta.normalize()).days)
        f["meses_como_socio"] = round(f["dias_como_socio"] / 30.0, 1)

        # Asistencias
        mis_a = asistencias[asistencias["socio_id"] == sid] if not asistencias.empty else pd.DataFrame()
        if not mis_a.empty and "fecha_hora" in mis_a.columns:
            fechas = series_to_local(mis_a["fecha_hora"])
            # Días calendario desde la última asistencia (en hora local)
            f["dias_sin_asistir"] = max(0, (today.normalize() - fechas.max().normalize()).days)
            f["visitas_ultimos_7d"] = int((fechas >= today - timedelta(days=7)).sum())
            f["visitas_ultimos_30d"] = int((fechas >= today - timedelta(days=30)).sum())
            sa = (fechas >= today - timedelta(days=7)).sum()
            sp = ((fechas >= today - timedelta(days=14)) & (fechas < today - timedelta(days=7))).sum()
            f["tendencia_visitas"] = round((sa - sp) / max(sp, 1), 2)
            horas = fechas.dt.hour
            f["hora_preferida"] = int(horas.mode().iloc[0]) if len(horas) > 0 else 18
            f["variacion_horario"] = round(float(horas.std()), 2) if len(horas) > 1 else 0.0
        else:
            f.update({"dias_sin_asistir": f["dias_como_socio"], "visitas_ultimos_7d": 0, "visitas_ultimos_30d": 0, "tendencia_visitas": -1.0, "hora_preferida": 18, "variacion_horario": 0.0})

        # Reservas de clases
        mis_r = reservas[reservas["socio_id"] == sid] if not reservas.empty else pd.DataFrame()
        if not mis_r.empty:
            fechas_r = series_to_local(mis_r["fecha"])
            r30 = mis_r[fechas_r >= today - timedelta(days=30)]
            f["clases_reservadas_30d"] = len(r30)
            f["clases_asistidas_30d"] = int((r30["estado"] == "asistio").sum()) if "estado" in r30.columns else 0
            f["ratio_asistencia_clases"] = round(f["clases_asistidas_30d"] / max(f["clases_reservadas_30d"], 1), 2)
        else:
            f.update({"clases_reservadas_30d": 0, "clases_asistidas_30d": 0, "ratio_asistencia_clases": 0.0})

        # Pagos
        mis_p = pagos[pagos["socio_id"] == sid] if not pagos.empty else pd.DataFrame()
        if not mis_p.empty:
            f["tiene_deuda"] = bool(mis_p["estado"].isin(["pendiente", "vencido"]).any())
            pg = mis_p[mis_p["estado"] == "pagado"]
            f["ltv"] = float(pg["monto"].astype(float).sum()) if not pg.empty else 0.0
            f["ticket_promedio_socio"] = float(pg["monto"].astype(float).mean()) if not pg.empty else 0.0
        else:
            f.update({"tiene_deuda": False, "ltv": 0.0, "ticket_promedio_socio": 0.0})

        # Membresía
        mis_m = membresias[membresias["socio_id"] == sid] if not membresias.empty else pd.DataFrame()
        if not mis_m.empty:
            act = mis_m[mis_m["estado"] == "activa"].sort_values("fecha_fin")
            if not act.empty:
                fecha_fin = to_local(act.iloc[-1]["fecha_fin"])
                f["dias_para_vencimiento"] = max(0, (fecha_fin.normalize() - today.normalize()).days)
                f["precio_membresia"] = float(act.iloc[-1].get("precio_pactado", 0))
                f["membresia_estado"] = "activa"
            else:
                f.update({"dias_para_vencimiento": 0, "precio_membresia": 0.0, "membresia_estado": mis_m.iloc[-1]["estado"]})
        else:
            f.update({"dias_para_vencimiento": 0, "precio_membresia": 0.0, "membresia_estado": "sin_membresia"})

        f["asistio_ultimo_mes"] = f["visitas_ultimos_30d"] > 0
        features.append(f)

    df = pd.DataFrame(features)
    logger.info(f"  Features: {len(df)} socios procesados")
    return df


def calcular_score(row, cfg=None):
    """Score de riesgo de deserción de UN socio (0 a 100).

    Modelo de reglas ponderadas: parte de un puntaje base y suma o resta puntos
    según seis factores de comportamiento. Los puntos y umbrales vienen de
    SCORING_CONFIG (editables desde el módulo Configuración).
    """
    cfg = cfg or SCORING_CONFIG
    score = cfg["score_base"]

    # 1) Días sin asistir (+28 / +20 / +10 / -12)
    dias_inactivo = row.get("dias_sin_asistir", 0)
    inact = cfg["inactividad"]
    if dias_inactivo > inact["muy_alta"]["umbral"]:
        score += inact["muy_alta"]["puntos"]
    elif dias_inactivo > inact["alta"]["umbral"]:
        score += inact["alta"]["puntos"]
    elif dias_inactivo > inact["media"]["umbral"]:
        score += inact["media"]["puntos"]
    elif dias_inactivo <= inact["baja"]["umbral"]:
        score -= inact["baja"]["bonus"]

    # 2) Días para el vencimiento de la membresía (+15 / +10 / +5 / -5)
    dias_vencimiento = row.get("dias_para_vencimiento", 0)
    venc = cfg["vencimiento"]
    if dias_vencimiento == 0:
        score += venc["vencida"]["puntos"]
    elif dias_vencimiento <= venc["critica"]["umbral"]:
        score += venc["critica"]["puntos"]
    elif dias_vencimiento <= venc["proxima"]["umbral"]:
        score += venc["proxima"]["puntos"]
    elif dias_vencimiento > venc["lejana"]["umbral"]:
        score -= venc["lejana"]["bonus"]

    # 3) Tendencia de visitas semana actual vs anterior (+12 / -8)
    tendencia = row.get("tendencia_visitas", 0)
    tend = cfg["tendencia"]
    if tendencia < tend["negativa"]["umbral"]:
        score += tend["negativa"]["puntos"]
    elif tendencia > tend["positiva"]["umbral"]:
        score -= tend["positiva"]["bonus"]

    # 4) Deuda pendiente (+10)
    if row.get("tiene_deuda", False):
        score += cfg["deuda"]["puntos"]

    # 5) Ratio de asistencia a clases reservadas (+8), solo si reservó clases
    ratio_clases = row.get("ratio_asistencia_clases", 0)
    if ratio_clases < cfg["ratio_clases"]["umbral"] and row.get("clases_reservadas_30d", 0) > 0:
        score += cfg["ratio_clases"]["puntos"]

    # 6) Antigüedad en meses (+8 socio nuevo / -5 socio veterano)
    meses_socio = row.get("meses_como_socio", 0)
    antig = cfg["antiguedad"]
    if meses_socio < antig["nuevo"]["umbral"]:
        score += antig["nuevo"]["puntos"]
    elif meses_socio > antig["veterano"]["umbral"]:
        score -= antig["veterano"]["bonus"]

    # Acotado al rango 0-100
    return max(0, min(100, round(score)))


def clasificar_riesgo(score, cfg=None):
    """alto: > 70 | medio: 41 a 70 | bajo: <= 40 (con los umbrales por defecto)."""
    niveles = (cfg or SCORING_CONFIG)["nivel_riesgo"]
    if score > niveles["alto"]:
        return "alto"
    if score > niveles["medio"]:
        return "medio"
    return "bajo"


def score_churn(df):
    """Aplica el scoring de deserción a todos los socios del DataFrame de features."""
    logger.info("ETAPA 4 — SCORING DE DESERCIÓN (reglas ponderadas)")
    df["risk_score"] = df.apply(calcular_score, axis=1)
    df["risk_level"] = df["risk_score"].apply(clasificar_riesgo)
    logger.info(f"  Alto: {(df['risk_level']=='alto').sum()} | Medio: {(df['risk_level']=='medio').sum()} | Bajo: {(df['risk_level']=='bajo').sum()}")
    return df


def generate_recommendations(df, tables):
    logger.info("ETAPA 5 — ACCIONES SUGERIDAS (plantillas por nivel de riesgo)")
    names = {}
    sa = tables.get("socios_activos", pd.DataFrame())
    if not sa.empty:
        names = dict(zip(sa["id"].astype(str), sa["nombre"]))
    def rec(row):
        nombre = names.get(str(row.get("socio_id", "")), "Socio").split(" ")[0]
        risk_level = row.get("risk_level")
        dias_inactivo = row.get("dias_sin_asistir", 0)
        tiene_deuda = row.get("tiene_deuda")
        dias_vencimiento = row.get("dias_para_vencimiento", 0)
        tmpl = RECOMENDACIONES_TEMPLATES
        if risk_level == "alto":
            if dias_inactivo > 21:
                return tmpl["urgente_inactividad"].format(nombre=nombre, dias=dias_inactivo)
            if dias_inactivo > 14:
                return tmpl["alerta_inactividad"].format(nombre=nombre, dias=dias_inactivo)
            if tiene_deuda and dias_vencimiento <= 7:
                return tmpl["critico_deuda_vencimiento"].format(nombre=nombre, dias_vencimiento=dias_vencimiento)
            if dias_vencimiento <= 3:
                return tmpl["urgente_vencimiento"].format(nombre=nombre, dias_vencimiento=dias_vencimiento)
            return tmpl["alerta_abandono"].format(nombre=nombre)
        elif risk_level == "medio":
            if dias_inactivo > 7:
                return tmpl["monitorear_inactividad"].format(nombre=nombre, dias=dias_inactivo)
            return tmpl["seguimiento_desenganche"].format(nombre=nombre)
        return tmpl["ok_activo"].format(nombre=nombre)
    df["recomendacion"] = df.apply(rec, axis=1)
    return df


def _calcular_kpis_retencion(df_metricas, tables):
    total = len(df_metricas)
    bajas = tables.get("bajas_mes", pd.DataFrame())
    inicio = max(len(tables.get("socios_inicio_mes", pd.DataFrame())), 1)

    tasa_churn = round(len(bajas) / inicio, 4)
    socios_riesgo = int((df_metricas["risk_level"] == "alto").sum())
    dias_sin_asistir_promedio = round(float(df_metricas["dias_sin_asistir"].mean()), 1)
    ticket_prom = float(df_metricas["ticket_promedio_socio"].mean()) if total > 0 else 0
    vida_prom = float(df_metricas["meses_como_socio"].mean()) if total > 0 else 0
    ltv_prom = round(ticket_prom * vida_prom, 2)
    tasa_ret = round(1 - tasa_churn, 4)
    asisten = int(df_metricas["asistio_ultimo_mes"].sum())
    ratio_asistencia_activos = round(asisten / max(total, 1), 4)

    return {
        "tasa_churn_mensual": tasa_churn,
        "socios_en_riesgo": socios_riesgo,
        "dias_sin_asistir_promedio": dias_sin_asistir_promedio,
        "ltv_promedio": ltv_prom,
        "tasa_retencion": tasa_ret,
        "ratio_asistencia_activos": ratio_asistencia_activos,
        "socios_activos": total,
        "socios_riesgo_alto": int((df_metricas["risk_level"] == "alto").sum()),
        "socios_riesgo_medio": int((df_metricas["risk_level"] == "medio").sum()),
        "socios_riesgo_bajo": int((df_metricas["risk_level"] == "bajo").sum()),
        "socios_que_asisten": asisten,
    }


def _calcular_kpis_capacidad(asistencias, config):
    today = now_local()
    hora_pico = 18
    cantidad_pico = 0
    ociosas = 0

    if not asistencias.empty and "fecha_hora" in asistencias.columns:
        fechas_asist = series_to_local(asistencias["fecha_hora"])
        asistencias_ultimo_mes = asistencias[fechas_asist >= today - timedelta(days=config["ventana_dias"])]
        if not asistencias_ultimo_mes.empty:
            fechas_ultimo_mes = series_to_local(asistencias_ultimo_mes["fecha_hora"])
            dias_unicos = fechas_ultimo_mes.dt.date.nunique()
            conteo_por_hora = fechas_ultimo_mes.dt.hour.value_counts()
            hora_pico = int(conteo_por_hora.idxmax())
            cantidad_pico = int(conteo_por_hora.max())
            for h in range(config["hora_apertura"], config["hora_cierre"]):
                cnt = int((fechas_ultimo_mes.dt.hour == h).sum())
                if (cnt / max(dias_unicos, 1)) / config["capacidad_maxima"] < config["umbral_hora_ociosa"]:
                    ociosas += 1

    return {
        "pico_demanda_hora": hora_pico,
        "pico_demanda_cantidad": cantidad_pico,
        "horas_capacidad_ociosa": ociosas,
    }


def _calcular_kpis_financieros(pagos, gastos, membresias_activas, df_metricas):
    total = len(df_metricas)
    socios_riesgo = int((df_metricas["risk_level"] == "alto").sum())
    asisten = int(df_metricas["asistio_ultimo_mes"].sum())
    today = now_local()

    mrr = float(membresias_activas["precio_pactado"].astype(float).sum()) if not membresias_activas.empty and "precio_pactado" in membresias_activas.columns else 0.0

    ing_mes = 0.0
    if not pagos.empty and "fecha_pago" in pagos.columns:
        fechas_pago = pd.to_datetime(pagos["fecha_pago"], errors="coerce")
        if fechas_pago.dt.tz is None:
            fechas_pago = fechas_pago.dt.tz_localize(TZ_LOCAL)
        pagos_mes = pagos[(pagos["estado"] == "pagado") & (fechas_pago >= today - timedelta(days=30))]
        if not pagos_mes.empty:
            ing_mes = float(pagos_mes["monto"].astype(float).sum())

    ticket = round(ing_mes / max(total, 1), 2)
    morosidad = round(int(df_metricas["tiene_deuda"].sum()) / max(total, 1), 4)

    g_mes = 0.0
    if not gastos.empty:
        fechas_gasto = pd.to_datetime(gastos["fecha"], errors="coerce")
        if fechas_gasto.dt.tz is None:
            fechas_gasto = fechas_gasto.dt.tz_localize(TZ_LOCAL)
        gastos_periodo = gastos[(fechas_gasto >= today - timedelta(days=30)) | (gastos["recurrente"] == True)]
        if not gastos_periodo.empty:
            g_mes = float(gastos_periodo["monto"].astype(float).sum())

    ing_calc = max(ing_mes, mrr)
    margen = round((ing_calc - g_mes) / max(ing_calc, 1), 4)
    ing_riesgo = round(mrr * (socios_riesgo / max(total, 1)), 2)
    costo_sa = round(g_mes / max(asisten, 1), 2)

    return {
        "mrr": mrr,
        "ticket_promedio": ticket,
        "tasa_morosidad": morosidad,
        "margen_operativo": margen,
        "ingresos_en_riesgo": ing_riesgo,
        "costo_por_socio_activo": costo_sa,
        "gastos_totales_mes": g_mes,
        "ingresos_totales_mes": ing_calc,
    }


def load_to_warehouse(df_metricas, tables):
    logger.info("ETAPA 6 — LOAD (DuckDB)")
    con = duckdb.connect(DUCKDB_PATH)

    con.execute("CREATE TABLE IF NOT EXISTS fact_socio_metricas (fecha_calculo DATE, socio_id VARCHAR, socio_nombre VARCHAR, dias_como_socio INTEGER, meses_como_socio FLOAT, dias_sin_asistir INTEGER, visitas_ultimos_7d INTEGER, visitas_ultimos_30d INTEGER, tendencia_visitas FLOAT, clases_reservadas_30d INTEGER, clases_asistidas_30d INTEGER, ratio_asistencia_clases FLOAT, tiene_deuda BOOLEAN, dias_para_vencimiento INTEGER, ltv FLOAT, ticket_promedio_socio FLOAT, precio_membresia FLOAT, membresia_estado VARCHAR, hora_preferida INTEGER, variacion_horario FLOAT, asistio_ultimo_mes BOOLEAN, risk_score INTEGER, risk_level VARCHAR, recomendacion VARCHAR)")
    con.execute("CREATE TABLE IF NOT EXISTS fact_kpis_diarios (fecha DATE, tasa_churn_mensual FLOAT, socios_en_riesgo INTEGER, dias_sin_asistir_promedio FLOAT, ltv_promedio FLOAT, tasa_retencion FLOAT, pico_demanda_hora INTEGER, pico_demanda_cantidad INTEGER, horas_capacidad_ociosa INTEGER, ratio_asistencia_activos FLOAT, mrr FLOAT, ticket_promedio FLOAT, tasa_morosidad FLOAT, margen_operativo FLOAT, ingresos_en_riesgo FLOAT, costo_por_socio_activo FLOAT, socios_activos INTEGER, socios_riesgo_alto INTEGER, socios_riesgo_medio INTEGER, socios_riesgo_bajo INTEGER, socios_que_asisten INTEGER, gastos_totales_mes FLOAT, ingresos_totales_mes FLOAT)")
    con.execute("CREATE TABLE IF NOT EXISTS fact_ocupacion_horaria (fecha DATE, hora INTEGER, asistencias INTEGER, capacidad_maxima INTEGER, ocupacion FLOAT)")
    con.execute("CREATE TABLE IF NOT EXISTS fact_clases_stats (fecha DATE, clase_nombre VARCHAR, asistencia_promedio FLOAT, capacidad INTEGER, ocupacion FLOAT)")
    con.execute("CREATE TABLE IF NOT EXISTS fact_retencion_plan (fecha DATE, plan_id VARCHAR, plan_nombre VARCHAR, socios_total INTEGER, socios_renovaron INTEGER, tasa_retencion FLOAT)")
    con.execute("CREATE TABLE IF NOT EXISTS gastos_mensuales (fecha DATE, categoria VARCHAR, concepto VARCHAR, monto FLOAT, recurrente BOOLEAN)")

    td = date.today().isoformat()
    con.execute(f"DELETE FROM fact_socio_metricas WHERE fecha_calculo = '{td}'")
    for t in ["fact_kpis_diarios", "fact_ocupacion_horaria", "fact_clases_stats", "fact_retencion_plan", "gastos_mensuales"]:
        con.execute(f"DELETE FROM {t} WHERE fecha = '{td}'")

    # Métricas por socio
    dl = df_metricas.copy()
    dl["socio_id"] = dl["socio_id"].astype(str)
    cols = "fecha_calculo, socio_id, socio_nombre, dias_como_socio, meses_como_socio, dias_sin_asistir, visitas_ultimos_7d, visitas_ultimos_30d, tendencia_visitas, clases_reservadas_30d, clases_asistidas_30d, ratio_asistencia_clases, tiene_deuda, dias_para_vencimiento, ltv, ticket_promedio_socio, precio_membresia, membresia_estado, hora_preferida, variacion_horario, asistio_ultimo_mes, risk_score, risk_level, recomendacion"
    dl = dl[cols.split(", ")]
    con.execute("INSERT INTO fact_socio_metricas BY NAME SELECT * FROM dl")
    logger.info(f"  fact_socio_metricas: {len(dl)} registros")

    # KPIs diarios — calculados por dimensión y mergeados
    kpis_retencion = _calcular_kpis_retencion(df_metricas, tables)
    kpis_capacidad = _calcular_kpis_capacidad(tables.get("asistencias", pd.DataFrame()), GYM_CONFIG)
    kpis_financieros = _calcular_kpis_financieros(
        tables.get("pagos", pd.DataFrame()),
        tables.get("gastos", pd.DataFrame()),
        tables.get("membresias_activas", pd.DataFrame()),
        df_metricas,
    )
    kpi = pd.DataFrame([{"fecha": td, **kpis_retencion, **kpis_capacidad, **kpis_financieros}])
    con.execute("INSERT INTO fact_kpis_diarios BY NAME SELECT * FROM kpi")
    logger.info(
        f"  KPIs: Churn {kpis_retencion['tasa_churn_mensual']:.1%} | "
        f"Ret {kpis_retencion['tasa_retencion']:.1%} | "
        f"MRR ${kpis_financieros['mrr']:,.0f} | "
        f"Riesgo {kpis_retencion['socios_en_riesgo']}"
    )

    # Ocupación horaria
    asist = tables.get("asistencias", pd.DataFrame())
    today = now_local()
    if not asist.empty and "fecha_hora" in asist.columns:
        fechas_asist = series_to_local(asist["fecha_hora"])
        asistencias_ultimo_mes = asist[fechas_asist >= today - timedelta(days=GYM_CONFIG["ventana_dias"])]
        if not asistencias_ultimo_mes.empty:
            fechas_ultimo_mes = series_to_local(asistencias_ultimo_mes["fecha_hora"])
            dias_unicos = fechas_ultimo_mes.dt.date.nunique()
            rows = []
            for h in range(GYM_CONFIG["hora_apertura"], GYM_CONFIG["hora_cierre"]):
                cnt = int((fechas_ultimo_mes.dt.hour == h).sum())
                avg = round(cnt / max(dias_unicos, 1))
                occ = round(avg / GYM_CONFIG["capacidad_maxima"], 4)
                rows.append({"fecha": td, "hora": h, "asistencias": avg, "capacidad_maxima": GYM_CONFIG["capacidad_maxima"], "ocupacion": occ})
            occ_df = pd.DataFrame(rows)
            con.execute("INSERT INTO fact_ocupacion_horaria BY NAME SELECT * FROM occ_df")
            logger.info(f"  fact_ocupacion_horaria: {len(rows)} franjas")

    # Stats por clase
    clases = tables.get("clases", pd.DataFrame())
    reservas = tables.get("reservas_clases", pd.DataFrame())
    if not clases.empty and not reservas.empty:
        clases_rows = []
        for _, clase in clases.iterrows():
            rc = reservas[(reservas["clase_id"] == clase["id"]) & (reservas["estado"] == "asistio")] if "estado" in reservas.columns else pd.DataFrame()
            fechas_unicas = rc["fecha"].nunique() if not rc.empty else 0
            avg = round(len(rc) / max(fechas_unicas, 1), 1)
            clases_rows.append({"fecha": td, "clase_nombre": clase["nombre"], "asistencia_promedio": avg, "capacidad": int(clase["capacidad"]), "ocupacion": round(avg / max(int(clase["capacidad"]), 1), 4)})
        if clases_rows:
            cls_df = pd.DataFrame(clases_rows)
            con.execute("INSERT INTO fact_clases_stats BY NAME SELECT * FROM cls_df")
            logger.info(f"  fact_clases_stats: {len(clases_rows)} clases")

    # Retención por plan
    memb_all = tables.get("membresias", pd.DataFrame())
    planes = tables.get("planes", pd.DataFrame())
    if not memb_all.empty and not planes.empty:
        planes_rows = []
        for _, plan in planes.iterrows():
            membresias_plan = memb_all[memb_all["plan_id"] == plan["id"]]
            total_plan = len(membresias_plan)
            activas_plan = len(membresias_plan[membresias_plan["estado"] == "activa"])
            planes_rows.append({"fecha": td, "plan_id": str(plan["id"]), "plan_nombre": plan["nombre"], "socios_total": total_plan, "socios_renovaron": activas_plan, "tasa_retencion": round(activas_plan / max(total_plan, 1), 4)})
        if planes_rows:
            plan_df = pd.DataFrame(planes_rows)
            con.execute("INSERT INTO fact_retencion_plan BY NAME SELECT * FROM plan_df")
            logger.info(f"  fact_retencion_plan: {len(planes_rows)} planes")

    # Gastos mensuales (para gráficos de distribución por categoría)
    gastos_raw = tables.get("gastos", pd.DataFrame())
    if not gastos_raw.empty:
        gm = gastos_raw[["categoria", "concepto", "monto", "recurrente"]].copy()
        gm["fecha"] = td
        gm["monto"] = gm["monto"].astype(float)
        gm = gm[["fecha", "categoria", "concepto", "monto", "recurrente"]]
        con.execute("INSERT INTO gastos_mensuales BY NAME SELECT * FROM gm")
        logger.info(f"  gastos_mensuales: {len(gm)} registros")

    con.close()
    logger.info("  LOAD completado")


def run_pipeline():
    logger.info("=" * 55)
    logger.info("  BENEFIT — Pipeline ETL de analítica predictiva")
    logger.info("=" * 55)
    if not DATABASE_URL:
        logger.error("Falta DATABASE_URL_SYNC en el archivo .env (ver .env.example)")
        return False
    engine = create_engine(DATABASE_URL)
    actualizar_estados(engine)

    # Leer configuración dinámica desde PostgreSQL con fallback a defaults
    try:
        config_df = pd.read_sql("SELECT clave, valor FROM configuracion", engine)
        config = {row["clave"]: row["valor"] for _, row in config_df.iterrows()}
        logger.info(f"  Configuración cargada: {len(config)} parámetros desde BD")
    except Exception as e:
        config = {}
        logger.warning(f"  No se pudo leer configuración de BD, usando defaults: {e}")

    GYM_CONFIG.update({
        "capacidad_maxima":   int(config.get("capacidad_maxima",   GYM_CONFIG["capacidad_maxima"])),
        "hora_apertura":      int(config.get("hora_apertura",      GYM_CONFIG["hora_apertura"])),
        "hora_cierre":        int(config.get("hora_cierre",        GYM_CONFIG["hora_cierre"])),
        "umbral_hora_ociosa": float(config.get("umbral_hora_ociosa", GYM_CONFIG["umbral_hora_ociosa"])),
        "ventana_dias":       int(config.get("ventana_dias",       GYM_CONFIG["ventana_dias"])),
    })
    SCORING_CONFIG["score_base"] = int(config.get("score_base", SCORING_CONFIG["score_base"]))
    SCORING_CONFIG["inactividad"]["muy_alta"]["puntos"] = int(config.get("peso_dias_sin_asistir_21", SCORING_CONFIG["inactividad"]["muy_alta"]["puntos"]))
    SCORING_CONFIG["inactividad"]["alta"]["puntos"]     = int(config.get("peso_dias_sin_asistir_14", SCORING_CONFIG["inactividad"]["alta"]["puntos"]))
    SCORING_CONFIG["inactividad"]["media"]["puntos"]    = int(config.get("peso_dias_sin_asistir_7",  SCORING_CONFIG["inactividad"]["media"]["puntos"]))
    SCORING_CONFIG["inactividad"]["baja"]["bonus"]      = int(config.get("bonus_asistencia_reciente", SCORING_CONFIG["inactividad"]["baja"]["bonus"]))
    SCORING_CONFIG["vencimiento"]["vencida"]["puntos"]  = int(config.get("peso_vencimiento_hoy",     SCORING_CONFIG["vencimiento"]["vencida"]["puntos"]))
    SCORING_CONFIG["deuda"]["puntos"]                   = int(config.get("peso_deuda",               SCORING_CONFIG["deuda"]["puntos"]))
    SCORING_CONFIG["nivel_riesgo"]["alto"]              = int(config.get("umbral_riesgo_alto",        SCORING_CONFIG["nivel_riesgo"]["alto"]))
    SCORING_CONFIG["nivel_riesgo"]["medio"]             = int(config.get("umbral_riesgo_medio",       SCORING_CONFIG["nivel_riesgo"]["medio"]))

    tables = extract(engine)
    if not validate(tables):
        return False
    df = transform(tables)
    if df.empty:
        return False
    df = score_churn(df)
    df = generate_recommendations(df, tables)
    load_to_warehouse(df, tables)
    logger.info("=" * 55)
    logger.info("  Pipeline completado exitosamente")
    logger.info("=" * 55)
    return True


if __name__ == "__main__":
    run_pipeline()