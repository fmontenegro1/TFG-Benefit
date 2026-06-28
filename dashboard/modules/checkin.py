"""Check-in de socios — HU-009: Registro de asistencias."""
import streamlit as st
import pandas as pd
from datetime import date, datetime, timedelta
from collections import Counter
from typing import Callable, Any


# ---------------------------------------------------------------------------
# Constantes de dominio
# ---------------------------------------------------------------------------

TIPOS_ASISTENCIA = ["musculacion", "clase", "libre"]

TIPO_LABELS = {
    "musculacion": "🏋️ Musculación",
    "clase":       "🧘 Clase grupal",
    "libre":       "🆓 Libre",
}

METODO_LABELS = {
    "manual":    "Manual",
    "qr":        "QR",
    "huella":    "Huella",
    "importado": "Importado",
}

DIAS_SEMANA = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]

# Columnas que se muestran en cada tabla
COLUMNAS_HISTORIAL   = ["Fecha", "Hora", "Socio", "Tipo", "Método"]
COLUMNAS_RESUMEN_DIA = ["Hora", "Socio", "Tipo"]

# Rango horario del gimnasio (para el gráfico de barras)
HORA_APERTURA = 6
HORA_CIERRE   = 24


# ---------------------------------------------------------------------------
# Constantes de endpoints
# ---------------------------------------------------------------------------

ENDPOINT_SOCIOS      = "/api/socios"
ENDPOINT_CLASES      = "/api/clases"
ENDPOINT_ASISTENCIAS = "/api/asistencias"
ENDPOINT_MEMBRESIAS  = "/api/membresias"


# ---------------------------------------------------------------------------
# Template HTML de la tarjeta de socio
# ---------------------------------------------------------------------------

_CARD_SOCIO_HTML = """
<div style="background:#111113; border:1px solid #2a2a2e; border-radius:12px;
            padding:16px; margin:12px 0; display:flex; align-items:center; gap:16px;">
    <div style="font-size:36px;">👤</div>
    <div>
        <div style="color:#e8e8ec; font-weight:600; font-size:16px;">{nombre}</div>
        <div style="color:#888; font-size:13px;">
            DNI: {dni} &nbsp;·&nbsp; Tel: {telefono}
        </div>
        <div style="color:{estado_color}; font-size:13px; margin-top:4px;">
            {estado_texto}
        </div>
    </div>
</div>
"""

# ---------------------------------------------------------------------------
# Helpers de API
# ---------------------------------------------------------------------------

ApiCallable = Callable[..., Any]  # Tipo genérico para api_get / api_post


def _fetch_socios(api_get: ApiCallable, *, search: str = "", size: int = 100) -> list[dict]:
    """Obtiene la lista de socios activos. Maneja respuestas paginadas y listas simples."""
    params: dict[str, Any] = {"size": size, "activo": True}
    if search:
        params["search"] = search

    rs = api_get(ENDPOINT_SOCIOS, params=params)
    if not (rs and rs.status_code == 200):
        return []

    resp = rs.json()
    return resp.get("items", []) if isinstance(resp, dict) else resp


def _fetch_socios_map(api_get: ApiCallable, size: int = 200) -> dict[int, str]:
    """Retorna {socio_id: nombre} para resolver IDs numéricos en tablas."""
    socios = _fetch_socios(api_get, size=size)
    return {s["id"]: s["nombre"] for s in socios}


def _fetch_clases(api_get: ApiCallable) -> list[dict]:
    """Obtiene todas las clases disponibles."""
    rc = api_get(ENDPOINT_CLASES)
    return rc.json() if (rc and rc.status_code == 200) else []


def _fetch_asistencias(api_get: ApiCallable, desde: date, hasta: date, limit: int = 200) -> list[dict]:
    """Obtiene las asistencias dentro del rango de fechas [desde, hasta]."""
    params = {"limit": limit, "desde": str(desde), "hasta": str(hasta)}
    r = api_get(ENDPOINT_ASISTENCIAS, params=params)
    return r.json() if (r and r.status_code == 200) else []


def _fetch_asistencias_hoy(api_get: ApiCallable) -> list[dict]:
    """Caso especial de _fetch_asistencias para el día actual."""
    return _fetch_asistencias(api_get, date.today(), date.today())


def _socio_tiene_membresia_activa(api_get: ApiCallable, socio_id: int) -> bool:
    """Consulta si el socio tiene al menos una membresía en estado 'activa'."""
    rm = api_get(ENDPOINT_MEMBRESIAS, params={"socio_id": socio_id, "estado": "activa"})
    return bool(rm and rm.status_code == 200 and rm.json())


# ---------------------------------------------------------------------------
# Helpers de presentación
# ---------------------------------------------------------------------------

def _enrich_asistencias_df(df: pd.DataFrame, socios_map: dict[int, str]) -> pd.DataFrame:
    """
    Agrega columnas de display a partir de los datos crudos de asistencias.
    Columnas agregadas: Fecha, Hora, Socio, Tipo, Método.
    """
    df = df.copy()

    if "fecha_hora" in df.columns:
        dt          = pd.to_datetime(df["fecha_hora"])
        df["Fecha"] = dt.dt.strftime("%d/%m/%Y")
        df["Hora"]  = dt.dt.strftime("%H:%M")

    df["Socio"] = df["socio_id"].map(socios_map).fillna("Desconocido")
    df["Tipo"]  = df["tipo"].map(TIPO_LABELS).fillna(df["tipo"])

    if "metodo_checkin" in df.columns:
        df["Método"] = df["metodo_checkin"].map(METODO_LABELS).fillna("Manual")
    else:
        df["Método"] = "Manual"

    return df


def _columnas_presentes(df: pd.DataFrame, columnas: list[str]) -> list[str]:
    """Filtra la lista de columnas deseadas para devolver solo las que existen en el DataFrame."""
    return [c for c in columnas if c in df.columns]


def _mostrar_card_socio(socio: dict, tiene_membresia: bool) -> None:
    """Muestra una tarjeta visual con nombre, DNI, teléfono y estado de membresía del socio."""
    st.markdown(
        _CARD_SOCIO_HTML.format(
            nombre       = socio["nombre"],
            dni          = socio.get("dni", "S/D"),
            telefono     = socio.get("telefono", "S/D"),
            estado_color = "#22c55e" if tiene_membresia else "#f59e0b",
            estado_texto = "✅ Membresía activa" if tiene_membresia else "⚠️ Sin membresía activa",
        ),
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# Punto de entrada del módulo
# ---------------------------------------------------------------------------

def show(api_get: ApiCallable, api_post: ApiCallable) -> None:
    tab_checkin, tab_historial, tab_resumen = st.tabs([
        "✅ Registrar check-in",
        "📋 Historial",
        "📊 Resumen del día",
    ])

    with tab_checkin:
        _tab_registrar(api_get, api_post)

    with tab_historial:
        _tab_historial(api_get)

    with tab_resumen:
        _tab_resumen_dia(api_get)


# ---------------------------------------------------------------------------
# Tab 1: Registrar check-in
# ---------------------------------------------------------------------------

def _tab_registrar(api_get: ApiCallable, api_post: ApiCallable) -> None:
    st.markdown("##### Registrar entrada de socio")

    busqueda = st.text_input(
        "Buscar socio",
        placeholder="Nombre, DNI o email...",
        key="checkin_busqueda",
    )

    socios = _fetch_socios(api_get, search=busqueda)
    if not socios:
        st.info("No se encontraron socios activos.")
        return

    socio_sel, tipo = _seleccionar_socio_y_tipo(socios)
    clase_id        = _seleccionar_clase(api_get) if tipo == "clase" else None

    if socio_sel:
        tiene_membresia = _socio_tiene_membresia_activa(api_get, socio_sel["id"])
        _mostrar_card_socio(socio_sel, tiene_membresia)

    if st.button("✅ Registrar entrada", type="primary"):
        _registrar_asistencia(api_post, socio_sel, tipo, clase_id)


def _seleccionar_socio_y_tipo(socios: list[dict]) -> tuple[dict | None, str]:
    """Renderiza los selectboxes de socio y tipo; retorna los valores elegidos."""
    col_socio, col_tipo = st.columns([2, 1])

    with col_socio:
        socio_sel = st.selectbox(
            "Socio",
            socios,
            format_func=lambda s: f"{s['nombre']} — DNI: {s.get('dni', 'S/D')}",
            key="checkin_socio",
        )

    with col_tipo:
        tipo = st.selectbox(
            "Tipo de asistencia",
            TIPOS_ASISTENCIA,
            format_func=lambda t: TIPO_LABELS.get(t, t),
            key="checkin_tipo",
        )

    return socio_sel, tipo


def _seleccionar_clase(api_get: ApiCallable) -> int | None:
    """Muestra el selectbox de clases y retorna el ID elegido, o None si no hay clases."""
    clases = _fetch_clases(api_get)

    if not clases:
        st.warning("No hay clases registradas.")
        return None

    clase_sel = st.selectbox(
        "Clase",
        clases,
        format_func=lambda c: (
            f"{c['nombre']} — {DIAS_SEMANA[c['dia_semana']]} {str(c['hora_inicio'])[:5]}"
        ),
        key="checkin_clase",
    )
    return clase_sel["id"] if clase_sel else None


def _registrar_asistencia(
    api_post: ApiCallable,
    socio: dict | None,
    tipo: str,
    clase_id: int | None,
) -> None:
    """Envía el check-in a la API y muestra el resultado al usuario."""
    if not socio:
        st.error("Seleccioná un socio.")
        return

    payload: dict[str, Any] = {
        "socio_id":       socio["id"],
        "tipo":           tipo,
        "metodo_checkin": "manual",
    }
    if clase_id:
        payload["clase_id"] = clase_id

    respuesta = api_post(ENDPOINT_ASISTENCIAS, json=payload)

    if respuesta is None:
        st.error("No se pudo conectar con el servidor. Verificá tu conexión.")
        return

    if respuesta.status_code in (200, 201):
        hora_actual = datetime.now().strftime("%H:%M")
        st.success(f"✅ Check-in registrado — {socio['nombre']} a las {hora_actual}")
        st.balloons()
    else:
        try:
            detalle = respuesta.json().get("detail", respuesta.text)
        except Exception:
            detalle = respuesta.text
        st.error(f"Error al registrar: {detalle}")


# ---------------------------------------------------------------------------
# Tab 2: Historial de asistencias
# ---------------------------------------------------------------------------

def _tab_historial(api_get: ApiCallable) -> None:
    st.markdown("##### Historial de asistencias")

    fecha_desde, fecha_hasta, tipo_filtro = _filtros_historial()

    asistencias = _fetch_asistencias(api_get, fecha_desde, fecha_hasta)

    if tipo_filtro != "todos":
        asistencias = [a for a in asistencias if a.get("tipo") == tipo_filtro]

    if not asistencias:
        st.info("No hay asistencias en el período seleccionado.")
        return

    socios_map = _fetch_socios_map(api_get)
    df         = _enrich_asistencias_df(pd.DataFrame(asistencias), socios_map)

    st.dataframe(
        df[_columnas_presentes(df, COLUMNAS_HISTORIAL)],
        use_container_width=True,
        hide_index=True,
    )
    st.caption(f"Total: **{len(df)}** asistencias en el período")


def _filtros_historial() -> tuple[date, date, str]:
    """Renderiza los filtros de fecha y tipo; retorna (desde, hasta, tipo)."""
    col_desde, col_hasta, col_tipo = st.columns(3)

    with col_desde:
        fecha_desde = st.date_input(
            "Desde",
            value=date.today() - timedelta(days=6),
            key="hist_desde",
        )
    with col_hasta:
        fecha_hasta = st.date_input("Hasta", value=date.today(), key="hist_hasta")

    with col_tipo:
        tipo_filtro = st.selectbox(
            "Tipo",
            ["todos"] + TIPOS_ASISTENCIA,
            format_func=lambda t: "Todos" if t == "todos" else TIPO_LABELS.get(t, t),
            key="hist_tipo",
        )

    return fecha_desde, fecha_hasta, tipo_filtro


# ---------------------------------------------------------------------------
# Tab 3: Resumen del día
# ---------------------------------------------------------------------------

def _tab_resumen_dia(api_get: ApiCallable) -> None:
    st.markdown("##### Asistencias de hoy")

    asistencias = _fetch_asistencias_hoy(api_get)

    _mostrar_metricas_dia(asistencias)

    if not asistencias:
        st.info("Aún no hay asistencias registradas hoy.")
        return

    df = pd.DataFrame(asistencias)
    _mostrar_grafico_por_hora(df)

    st.divider()
    st.markdown("##### Últimas entradas")
    socios_map = _fetch_socios_map(api_get)
    df         = _enrich_asistencias_df(df, socios_map)

    st.dataframe(
        df[_columnas_presentes(df, COLUMNAS_RESUMEN_DIA)].head(30),
        use_container_width=True,
        hide_index=True,
    )


def _mostrar_metricas_dia(asistencias: list[dict]) -> None:
    """Muestra una métrica por cada tipo de asistencia más el total del día."""
    conteo_por_tipo = Counter(a.get("tipo", "musculacion") for a in asistencias)

    col_total, *cols_tipo = st.columns(1 + len(TIPOS_ASISTENCIA))
    col_total.metric("Total entradas hoy", len(asistencias))

    for col, tipo in zip(cols_tipo, TIPOS_ASISTENCIA):
        col.metric(TIPO_LABELS[tipo], conteo_por_tipo.get(tipo, 0))


def _mostrar_grafico_por_hora(df: pd.DataFrame) -> None:
    """Muestra un gráfico de barras con la distribución de entradas por hora del día."""
    if "fecha_hora" not in df.columns:
        return

    df         = df.copy()
    df["hora"] = pd.to_datetime(df["fecha_hora"]).dt.hour

    # fill_value=0 garantiza que aparezcan las horas sin entradas en el gráfico
    por_hora = (
        df.groupby("hora")
        .size()
        .reindex(range(HORA_APERTURA, HORA_CIERRE), fill_value=0)
        .rename("asistencias")
        .to_frame()
    )

    st.divider()
    st.caption("Distribución de entradas por hora")
    st.bar_chart(por_hora)
