"""Financiero — MRR, morosidad, margen operativo, costos, servicios."""
import streamlit as st
import pandas as pd
from modules.duckdb_helper import query as _q
from modules.utils import plotly_bar


def show():
    kpis = _q("SELECT * FROM fact_kpis_diarios ORDER BY fecha DESC LIMIT 1")
    if kpis.empty:
        st.warning("⚠️ Ejecutá el pipeline ETL para generar los datos financieros.")
        st.code("cd etl && python -m pipeline.main", language="bash")
        return

    k = kpis.iloc[0]
    hist = _q("SELECT * FROM fact_kpis_diarios ORDER BY fecha")

    def _delta(col, df, fmt="money"):
        if len(df) >= 2 and col in df.columns:
            prev = df.iloc[-2][col]
            curr = df.iloc[-1][col]
            diff = curr - prev
            return f"{diff:+.1%}" if fmt == "pct" else f"${diff:+,.0f}"
        return None

    # ── KPIs principales ──────────────────────────────────────
    st.markdown("##### 💰 Indicadores financieros")
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric(
        "MRR", f"${k['mrr']:,.0f}",
        delta=_delta("mrr", hist),
        help="Ingresos recurrentes mensuales (membresías activas × precio)",
    )
    c2.metric(
        "Ticket promedio", f"${k['ticket_promedio']:,.0f}",
        delta=_delta("ticket_promedio", hist),
        help="Ingresos del período / Socios activos",
    )
    c3.metric(
        "Morosidad", f"{k['tasa_morosidad']:.0%}",
        delta=_delta("tasa_morosidad", hist, "pct"),
        delta_color="inverse",
        help="Socios con deuda pendiente / Total socios activos",
    )
    c4.metric(
        "Margen operativo", f"{k['margen_operativo']:.0%}",
        delta=_delta("margen_operativo", hist, "pct"),
        help="(Ingresos − Gastos) / Ingresos",
    )
    c5.metric(
        "Ingresos en riesgo", f"${k['ingresos_en_riesgo']:,.0f}",
        delta=_delta("ingresos_en_riesgo", hist),
        delta_color="inverse",
        help="MRR × % de socios en riesgo alto",
    )

    # ── Tendencias financieras ─────────────────────────────────
    if len(hist) > 1:
        st.divider()
        st.markdown("##### 📈 Tendencias financieras")

        tab_mrr, tab_margen, tab_morosidad = st.tabs(["MRR y ticket", "Margen operativo", "Morosidad"])

        with tab_mrr:
            c1, c2 = st.columns(2)
            with c1:
                if "mrr" in hist.columns:
                    st.caption("MRR histórico ($)")
                    st.area_chart(hist.set_index("fecha")[["mrr"]], color=["#22c55e"])
            with c2:
                if "ticket_promedio" in hist.columns:
                    st.caption("Ticket promedio por socio ($)")
                    st.line_chart(hist.set_index("fecha")[["ticket_promedio"]], color=["#1E90FF"])

        with tab_margen:
            c1, c2 = st.columns(2)
            with c1:
                if "margen_operativo" in hist.columns:
                    st.caption("Margen operativo histórico (%)")
                    st.line_chart(hist.set_index("fecha")[["margen_operativo"]], color=["#22c55e"])
            with c2:
                if "ingresos_en_riesgo" in hist.columns:
                    st.caption("Ingresos en riesgo ($)")
                    st.area_chart(hist.set_index("fecha")[["ingresos_en_riesgo"]], color=["#ef4444"])

        with tab_morosidad:
            c1, c2 = st.columns(2)
            with c1:
                if "tasa_morosidad" in hist.columns:
                    st.caption("Evolución de la tasa de morosidad (%)")
                    st.area_chart(hist.set_index("fecha")[["tasa_morosidad"]], color=["#f59e0b"])
            with c2:
                if "costo_por_socio_activo" in hist.columns:
                    st.caption("Costo por socio activo ($)")
                    st.line_chart(hist.set_index("fecha")[["costo_por_socio_activo"]], color=["#a855f7"])

    # ── Costos ─────────────────────────────────────────────────
    if "costo_por_socio_activo" in k.index if hasattr(k, "index") else "costo_por_socio_activo" in k:
        st.divider()
        st.markdown("##### 🧾 Estructura de costos")
        c1, c2 = st.columns([1, 2])
        with c1:
            st.metric(
                "Costo por socio activo",
                f"${k['costo_por_socio_activo']:,.0f}",
                help="Gastos operativos totales / Socios que asistieron",
            )

        gastos_cat = _q(
            "SELECT categoria, SUM(monto) as total "
            "FROM gastos_mensuales GROUP BY categoria ORDER BY total DESC"
        )
        if not gastos_cat.empty:
            with c2:
                st.caption("Distribución de gastos por categoría ($)")
                fig = plotly_bar(gastos_cat, x="categoria", y="total", color="#f59e0b")
                st.plotly_chart(fig, use_container_width=True)

    # ── Servicios: clases ──────────────────────────────────────
    cl = _q(
        "SELECT * FROM fact_clases_stats "
        "WHERE fecha=(SELECT MAX(fecha) FROM fact_clases_stats) "
        "ORDER BY asistencia_promedio DESC"
    )
    if not cl.empty:
        st.divider()
        st.markdown("##### 🏋️ Rendimiento de servicios (clases grupales)")

        c1, c2 = st.columns(2)
        with c1:
            if "clase_nombre" in cl.columns and "asistencia_promedio" in cl.columns:
                st.caption("Asistencia promedio por clase")
                fig = plotly_bar(cl, x="clase_nombre", y="asistencia_promedio", color="#1E90FF")
                st.plotly_chart(fig, use_container_width=True)
        with c2:
            if "clase_nombre" in cl.columns and "ocupacion" in cl.columns:
                st.caption("Ocupación (%) por clase")
                fig = plotly_bar(cl, x="clase_nombre", y="ocupacion", color="#22c55e")
                st.plotly_chart(fig, use_container_width=True)

        cols_show = [
            c for c in ["clase_nombre", "asistencia_promedio", "capacidad", "ocupacion"]
            if c in cl.columns
        ]
        st.dataframe(
            cl[cols_show].rename(columns={
                "clase_nombre": "Clase",
                "asistencia_promedio": "Asistencia prom.",
                "capacidad": "Cupos",
                "ocupacion": "Ocupación (%)",
            }),
            use_container_width=True,
            hide_index=True,
        )

    # ── Socios por plan ────────────────────────────────────────
    plan_dist = _q(
        "SELECT * FROM fact_retencion_plan "
        "WHERE fecha=(SELECT MAX(fecha) FROM fact_retencion_plan) "
        "ORDER BY socios_total DESC"
    )
    if not plan_dist.empty and "plan_nombre" in plan_dist.columns:
        st.divider()
        st.markdown("##### 📦 Distribución de socios por plan")
        c1, c2 = st.columns(2)
        with c1:
            if "socios_total" in plan_dist.columns:
                st.caption("Cantidad de socios por plan")
                fig = plotly_bar(plan_dist, x="plan_nombre", y="socios_total", color="#1E90FF")
                st.plotly_chart(fig, use_container_width=True)
        with c2:
            if "tasa_retencion" in plan_dist.columns:
                st.caption("Tasa de retención por plan (%)")
                fig = plotly_bar(plan_dist, x="plan_nombre", y="tasa_retencion", color="#22c55e")
                st.plotly_chart(fig, use_container_width=True)
