"""Utilidades compartidas del dashboard — Funciones reutilizables entre módulos."""
import re
import streamlit as st


def extract_youtube_id(url: str) -> str | None:
    """Extrae el ID de un video de YouTube desde cualquier formato de URL."""
    if not url:
        return None
    patterns = [
        r'(?:youtube\.com/watch\?v=|youtu\.be/|youtube\.com/embed/)([a-zA-Z0-9_-]{11})',
        r'youtube\.com/shorts/([a-zA-Z0-9_-]{11})',
    ]
    for p in patterns:
        m = re.search(p, url)
        if m:
            return m.group(1)
    return None


def render_video(video_url: str = None, video_archivo: str = None, height: int = 200) -> None:
    """Renderiza un video de YouTube (embed), URL directa o placeholder."""
    if video_url:
        yt_id = extract_youtube_id(video_url)
        if yt_id:
            st.markdown(
                f'<iframe width="100%" height="{height}" '
                f'src="https://www.youtube.com/embed/{yt_id}" '
                f'frameborder="0" allow="accelerometer; autoplay; clipboard-write; '
                f'encrypted-media; gyroscope; picture-in-picture" allowfullscreen '
                f'style="border-radius:10px;"></iframe>',
                unsafe_allow_html=True,
            )
        else:
            st.video(video_url)
    elif video_archivo:
        st.video(video_archivo)
    else:
        st.markdown(
            f'<div style="background:#1a1a1e; border:1px solid #2a2a2e; border-radius:10px; '
            f'padding:40px; text-align:center; color:#888892;">🎬 Sin video</div>',
            unsafe_allow_html=True,
        )


def plotly_bar(df, x, y, color="#1E90FF", color_map=None, multi_y=None, barmode="group", height=None):
    """Return a Plotly bar figure styled for the Benefit dark theme.

    Args:
        df: DataFrame with the data (must NOT have the index pre-set).
        x: column name for the X axis.
        y: column name for the Y axis (single series).
        color: hex color for single-series bars.
        color_map: dict {x_value: hex_color} for categorical coloring.
        multi_y: list of column names for grouped multi-series bars.
        barmode: "group" | "relative" | "overlay".
        height: figure height in px (None = Plotly auto-size).
    """
    import plotly.express as px

    if multi_y:
        fig = px.bar(
            df, x=x, y=multi_y, barmode=barmode,
            color_discrete_sequence=["#1E90FF", "#a855f7", "#22c55e", "#f59e0b"],
        )
    elif color_map:
        fig = px.bar(df, x=x, y=y, color=x, color_discrete_map=color_map)
    else:
        fig = px.bar(df, x=x, y=y, color_discrete_sequence=[color])

    layout_kwargs = dict(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(26,26,30,0.9)",
        font=dict(color="#e8e8ec", family="Outfit, sans-serif", size=12),
        xaxis=dict(
            tickangle=-35,
            gridcolor="#2a2a2e",
            linecolor="#2a2a2e",
            title_text="",
            automargin=True,
        ),
        yaxis=dict(gridcolor="#2a2a2e", linecolor="#2a2a2e", title_text=""),
        margin=dict(l=0, r=0, t=10, b=70),
        showlegend=bool(multi_y),
        bargap=0.25,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    )
    if height is not None:
        layout_kwargs["height"] = height
    fig.update_layout(**layout_kwargs)
    fig.update_traces(marker_line_width=0)
    return fig


# Badges de dificultad usados en ejercicios y mi_rutina
DIF_BADGE = {
    "principiante": ("badge-active", "🟢"),
    "intermedio": ("badge-pending", "🟡"),
    "avanzado": ("badge-inactive", "🔴"),
}


# ═══════════════════════════════════════════════════════════
# Bloques reutilizables para armar pantallas nuevas
# ═══════════════════════════════════════════════════════════
def detalle_error(r, defecto="Error"):
    """Mensaje legible de una respuesta de la API (incluye los errores 422 de Pydantic)."""
    if r is None:
        return "Sin respuesta del servidor"
    try:
        detail = r.json().get("detail", defecto)
    except Exception:
        return r.text or defecto
    if isinstance(detail, list):  # 422: lista de errores de validación
        return "; ".join(f"{'.'.join(str(x) for x in d.get('loc', [])[1:])}: {d.get('msg', '')}" for d in detail)
    return str(detail)


def tarjetas_kpi(fila, tarjetas):
    """Muestra una fila de tarjetas st.metric.

    fila: registro con los valores (p. ej. la última fila de fact_kpis_diarios).
    tarjetas: lista de (título, columna, formato, ayuda); formato de Python, p. ej. "{:.1%}" o "${:,.0f}".
    """
    columnas = st.columns(len(tarjetas))
    for col, (titulo, campo, formato, ayuda) in zip(columnas, tarjetas):
        col.metric(titulo, formato.format(fila[campo]), help=ayuda)


def pantalla_listado(api_get, endpoint, titulo, columnas, monto=None, agrupar_por=None, params=None):
    """Pantalla estándar: trae un listado de la API y muestra total, gráfico y tabla.

    endpoint: ruta de la API, p. ej. "/api/gastos".
    columnas: dict {campo_de_la_api: "Título de columna"} en el orden a mostrar.
    monto: campo numérico a totalizar (opcional).
    agrupar_por: campo por el cual graficar la suma de `monto` (opcional).
    """
    import pandas as pd

    st.markdown(f"##### {titulo}")
    r = api_get(endpoint, params=params)
    if not r or r.status_code != 200:
        st.error(f"No se pudieron cargar los datos: {detalle_error(r)}")
        return None
    datos = r.json()
    df = pd.DataFrame(datos.get("items", datos) if isinstance(datos, dict) else datos)
    if df.empty:
        st.info("No hay registros.")
        return df

    if monto:
        df[monto] = df[monto].astype(float)  # la API envía los Decimal como texto
        c1, c2 = st.columns(2)
        c1.metric("Registros", len(df))
        c2.metric("Total", f"${df[monto].sum():,.0f}")
        if agrupar_por:
            resumen = df.groupby(agrupar_por, as_index=False)[monto].sum()
            st.plotly_chart(plotly_bar(resumen, x=agrupar_por, y=monto), use_container_width=True)

    st.dataframe(df[list(columnas)].rename(columns=columnas), use_container_width=True, hide_index=True)
    return df
