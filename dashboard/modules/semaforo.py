"""Semáforo de socios — Scoring de riesgo con recomendaciones de acción."""
import streamlit as st
import pandas as pd
from modules.duckdb_helper import query as _q


def show(api_get=None):
    df = _q(
        "SELECT * FROM fact_socio_metricas "
        "WHERE fecha_calculo=(SELECT MAX(fecha_calculo) FROM fact_socio_metricas) "
        "ORDER BY risk_score DESC"
    )
    if df.empty:
        st.warning("⚠️ Ejecutá el pipeline ETL para calcular el scoring de riesgo.")
        st.code("cd etl && python -m pipeline.main", language="bash")
        return

    # Cargar nombres de socios desde la API
    socios_map = {}
    if api_get:
        rs = api_get("/api/socios", params={"size": 500})
        if rs and rs.status_code == 200:
            resp = rs.json()
            items = resp.get("items", []) if isinstance(resp, dict) else resp
            socios_map = {str(s["id"]): s["nombre"] for s in items}

    df["nombre"] = (
        df["socio_id"].astype(str)
        .map(socios_map)
        .fillna("Socio " + df["socio_id"].astype(str).str[:8])
    )

    # ── Filtros ──
    c1, c2, c3, c4 = st.columns([2.5, 1.5, 1, 1])
    with c1:
        search = st.text_input(
            "🔍 Buscar socio",
            placeholder="Nombre o parte del nombre…",
            key="sem_search",
        )
    with c2:
        # Selectbox rápido para seleccionar un socio específico
        nombres_lista = ["Todos"] + sorted(df["nombre"].tolist())
        sel_nombre = st.selectbox("Socio específico", nombres_lista, key="sem_sel")
    with c3:
        fr = st.selectbox("Riesgo", ["Todos", "alto", "medio", "bajo"], key="sem_risk")
    with c4:
        fd = st.selectbox("Deuda", ["Todos", "Con deuda", "Sin deuda"], key="sem_deuda")

    f = df.copy()

    # Selectbox tiene prioridad sobre búsqueda de texto
    if sel_nombre != "Todos":
        f = f[f["nombre"] == sel_nombre]
    elif search:
        f = f[f["nombre"].str.lower().str.contains(search.lower(), na=False)]

    if fr != "Todos":
        f = f[f["risk_level"] == fr]
    if fd == "Con deuda":
        f = f[f["tiene_deuda"] == True]
    elif fd == "Sin deuda":
        f = f[f["tiene_deuda"] == False]

    # Contadores
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total filtrado", len(f))
    c2.metric("🔴 Riesgo alto", int((f["risk_level"] == "alto").sum()))
    c3.metric("🟡 Riesgo medio", int((f["risk_level"] == "medio").sum()))
    c4.metric("🟢 Riesgo bajo", int((f["risk_level"] == "bajo").sum()))

    if f.empty:
        st.info("No se encontraron socios con esos criterios.")
        return

    st.caption(
        "📲 Para contactar a los socios en riesgo alto: **Notificaciones → Envío masivo → "
        "Socios en riesgo alto (Semáforo)**. Cada envío queda registrado en el historial."
    )

    st.divider()

    risk_config = {
        "alto": ("badge-inactive", "🔴", "#ef4444"),
        "medio": ("badge-pending", "🟡", "#f59e0b"),
        "bajo": ("badge-active", "🟢", "#22c55e"),
    }

    for _, row in f.iterrows():
        level = row.get("risk_level", "bajo")
        badge_cls, emoji, color = risk_config.get(level, ("badge-blue", "⚪", "#1E90FF"))
        nombre = row.get("nombre", f"Socio {str(row.get('socio_id', ''))[:8]}")

        with st.container(border=True):
            c1, c2, c3, c4, c5 = st.columns([0.5, 2.5, 1, 1, 1])

            c1.markdown(f"### {emoji}")
            c2.markdown(
                f'**{nombre}** &nbsp; <span class="badge {badge_cls}">{level.upper()}</span> &nbsp; '
                f'<span style="color:#888;font-size:12px;">Score: {int(row["risk_score"])}</span>',
                unsafe_allow_html=True,
            )
            c3.caption(f"Sin asistir: {int(row['dias_sin_asistir'])}d")
            c4.caption(f"Visitas/mes: {int(row['visitas_ultimos_30d'])}")
            c5.caption(f"LTV: ${row['ltv']:,.0f}")

            with st.expander("📋 Detalle y recomendación"):
                dc1, dc2, dc3 = st.columns(3)
                with dc1:
                    st.markdown("**Actividad**")
                    st.write(f"Visitas 7d: **{int(row['visitas_ultimos_7d'])}**")
                    st.write(f"Tendencia: **{row['tendencia_visitas']:+.0%}**")
                    st.write(f"Hora preferida: **{int(row['hora_preferida'])}:00**")
                with dc2:
                    st.markdown("**Clases**")
                    st.write(f"Reservadas 30d: **{int(row['clases_reservadas_30d'])}**")
                    st.write(f"Asistidas 30d: **{int(row['clases_asistidas_30d'])}**")
                    st.write(f"Ratio: **{row['ratio_asistencia_clases']:.0%}**")
                with dc3:
                    st.markdown("**Financiero**")
                    deuda_txt = "Sí 🔴" if row["tiene_deuda"] else "No ✅"
                    st.write(f"Deuda: **{deuda_txt}**")
                    st.write(f"Vencimiento: **{int(row['dias_para_vencimiento'])}d**")
                    st.write(f"Antigüedad: **{row['meses_como_socio']:.0f} meses**")

                st.divider()
                rec = row.get("recomendacion", "Sin recomendación")
                if "URGENTE" in str(rec) or "CRITICO" in str(rec):
                    st.error(f"🚨 {rec}")
                elif "ALERTA" in str(rec) or "MONITOREAR" in str(rec):
                    st.warning(f"⚠️ {rec}")
                else:
                    st.success(f"✅ {rec}")
