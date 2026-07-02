"""Retención y churn — KPIs, tendencias, scoring de deserción."""
import streamlit as st
import pandas as pd
import plotly.express as px
from modules.duckdb_helper import query as _q
from modules.utils import plotly_bar


def show():
    kpis = _q("SELECT * FROM fact_kpis_diarios ORDER BY fecha DESC LIMIT 1")
    if kpis.empty:
        st.warning("⚠️ Los datos analíticos no están disponibles. Ejecutá el pipeline ETL:")
        st.code("cd etl && python -m pipeline.main", language="bash")
        return

    k = kpis.iloc[0]
    hist = _q("SELECT * FROM fact_kpis_diarios ORDER BY fecha")

    # ── KPIs principales ──────────────────────────────────────
    st.markdown("##### 🔄 Retención y deserción")

    def _delta(col, df, fmt="num"):
        if len(df) >= 2 and col in df.columns:
            prev = df.iloc[-2][col]
            curr = df.iloc[-1][col]
            diff = curr - prev
            return f"{diff:+.1%}" if fmt == "pct" else f"{diff:+.0f}"
        return None

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric(
        "Tasa de retención", f"{k['tasa_retencion']:.1%}",
        delta=_delta("tasa_retencion", hist, "pct"),
        help="1 − tasa de churn mensual",
    )
    c2.metric(
        "Tasa de churn", f"{k['tasa_churn_mensual']:.1%}",
        delta=_delta("tasa_churn_mensual", hist, "pct"),
        delta_color="inverse",
        help="Bajas del mes / Socios al inicio del mes",
    )
    c3.metric(
        "Socios en riesgo", int(k["socios_en_riesgo"]),
        delta=_delta("socios_en_riesgo", hist),
        delta_color="inverse",
        help="Score de riesgo > 60",
    )
    c4.metric(
        "LTV promedio", f"${k['ltv_promedio']:,.0f}",
        delta=_delta("ltv_promedio", hist),
        help="Ticket promedio × Meses de vida del socio",
    )
    c5.metric(
        "Días sin asistir (prom)", f"{k['dias_sin_asistir_promedio']:.1f}",
        delta=_delta("dias_sin_asistir_promedio", hist),
        delta_color="inverse",
        help="Promedio de inactividad del período",
    )

    # ── Tendencias históricas ──────────────────────────────────
    if len(hist) > 1:
        st.divider()
        st.markdown("##### 📈 Tendencias históricas")

        tab_ret, tab_riesgo, tab_ltv = st.tabs(["Retención / Churn", "Socios en riesgo", "LTV"])

        with tab_ret:
            c1, c2 = st.columns(2)
            with c1:
                st.caption("Tasa de churn mensual (%)")
                st.line_chart(
                    hist.set_index("fecha")[["tasa_churn_mensual"]],
                    color=["#ef4444"],
                )
            with c2:
                st.caption("Tasa de retención (%)")
                st.line_chart(
                    hist.set_index("fecha")[["tasa_retencion"]],
                    color=["#22c55e"],
                )

        with tab_riesgo:
            st.caption("Evolución de socios en riesgo de deserción")
            st.area_chart(
                hist.set_index("fecha")[["socios_en_riesgo"]],
                color=["#f59e0b"],
            )

        with tab_ltv:
            if "ltv_promedio" in hist.columns:
                c1, c2 = st.columns(2)
                with c1:
                    st.caption("LTV promedio histórico ($)")
                    st.line_chart(
                        hist.set_index("fecha")[["ltv_promedio"]],
                        color=["#1E90FF"],
                    )
                with c2:
                    if "dias_sin_asistir_promedio" in hist.columns:
                        st.caption("Días sin asistir (promedio)")
                        st.line_chart(
                            hist.set_index("fecha")[["dias_sin_asistir_promedio"]],
                            color=["#a855f7"],
                        )

    # ── Distribución de riesgo ─────────────────────────────────
    m = _q(
        "SELECT risk_level, COUNT(*) as cantidad FROM fact_socio_metricas "
        "WHERE fecha_calculo=(SELECT MAX(fecha_calculo) FROM fact_socio_metricas) "
        "GROUP BY risk_level"
    )
    if not m.empty:
        st.divider()
        st.markdown("##### 🎯 Distribución de riesgo de deserción")

        c1, c2 = st.columns(2)
        with c1:
            total_socios = m["cantidad"].sum()
            colores = {"alto": ("#ef4444", "🔴"), "medio": ("#f59e0b", "🟡"), "bajo": ("#22c55e", "🟢")}
            for _, row in m.iterrows():
                nivel = str(row["risk_level"])
                color, emoji = colores.get(nivel, ("#888", "⚪"))
                pct = row["cantidad"] / total_socios * 100 if total_socios else 0
                st.markdown(
                    f"""<div style="background:#111113; border:1px solid #2a2a2e; border-radius:10px;
                        padding:14px 18px; margin:6px 0; display:flex;
                        justify-content:space-between; align-items:center;">
                        <span style="color:#e8e8ec; font-weight:600; font-size:15px;">
                            {emoji}&nbsp; Riesgo {nivel.capitalize()}
                        </span>
                        <div style="text-align:right;">
                            <span style="color:{color}; font-weight:700; font-size:22px;">
                                {int(row['cantidad'])}
                            </span>
                            <span style="color:#888; font-size:13px;"> socios ({pct:.1f}%)</span>
                        </div>
                    </div>""",
                    unsafe_allow_html=True,
                )
        with c2:
            st.caption("Distribución por nivel de riesgo")
            fig = plotly_bar(
                m, x="risk_level", y="cantidad",
                color_map={"alto": "#ef4444", "medio": "#f59e0b", "bajo": "#22c55e"},
                height=240,
            )
            st.plotly_chart(fig, use_container_width=True)

    # ── Top socios en riesgo ───────────────────────────────────
    socios_riesgo = _q(
        "SELECT socio_nombre, risk_score, dias_sin_asistir, membresia_estado "
        "FROM fact_socio_metricas "
        "WHERE fecha_calculo=(SELECT MAX(fecha_calculo) FROM fact_socio_metricas) "
        "AND risk_level='alto' "
        "ORDER BY risk_score DESC LIMIT 20"
    )
    if not socios_riesgo.empty:
        st.divider()
        st.markdown("##### ⚠️ Top 20 socios con mayor riesgo de deserción")
        st.dataframe(
            socios_riesgo.rename(columns={
                "socio_nombre": "Socio",
                "risk_score": "Score (0–100)",
                "dias_sin_asistir": "Días sin asistir",
                "membresia_estado": "Estado membresía",
            }),
            use_container_width=True,
            hide_index=True,
        )

    # ── Retención por plan ─────────────────────────────────────
    p = _q(
        "SELECT * FROM fact_retencion_plan "
        "WHERE fecha=(SELECT MAX(fecha) FROM fact_retencion_plan) "
        "ORDER BY tasa_retencion DESC"
    )
    if not p.empty:
        st.divider()
        st.markdown("##### 📋 Retención por tipo de membresía")

        c1, c2 = st.columns([1.5, 1])
        with c1:
            cols = [
                c for c in ["plan_nombre", "socios_total", "socios_renovaron", "tasa_retencion"]
                if c in p.columns
            ]
            st.dataframe(
                p[cols].rename(columns={
                    "plan_nombre": "Plan",
                    "socios_total": "Total socios",
                    "socios_renovaron": "Renovaron",
                    "tasa_retencion": "Retención (%)",
                }),
                use_container_width=True,
                hide_index=True,
            )
        with c2:
            if "plan_nombre" in p.columns and "tasa_retencion" in p.columns:
                st.caption("Retención (%) por plan")
                fig = plotly_bar(p, x="plan_nombre", y="tasa_retencion", color="#1E90FF", height=260)
                st.plotly_chart(fig, use_container_width=True)
