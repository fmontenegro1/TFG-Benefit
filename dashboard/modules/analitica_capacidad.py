"""Capacidad y ocupación — Franjas horarias, días, tendencias."""
import streamlit as st
import pandas as pd
from modules.duckdb_helper import query as _q
from modules.utils import plotly_bar


def show():
    kpis = _q("SELECT * FROM fact_kpis_diarios ORDER BY fecha DESC LIMIT 1")
    if kpis.empty:
        st.warning("⚠️ Ejecutá el pipeline ETL para generar los datos de capacidad.")
        st.code("cd etl && python -m pipeline.main", language="bash")
        return

    k = kpis.iloc[0]
    hist = _q("SELECT * FROM fact_kpis_diarios ORDER BY fecha")

    # ── KPIs principales ──────────────────────────────────────
    st.markdown("##### 🏢 Ocupación y capacidad")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric(
        "Hora pico", f"{int(k['pico_demanda_hora'])}:00 hs",
        help="Franja horaria con más asistencias",
    )
    c2.metric(
        "Ratio de asistencia", f"{k['ratio_asistencia_activos']:.0%}",
        help="Socios únicos que asistieron / Total socios activos",
    )
    c3.metric(
        "Socios que asisten", int(k["socios_que_asisten"]),
        help="Cantidad de socios únicos con asistencia en el período",
    )
    c4.metric(
        "Horas ociosas", f"{int(k['horas_capacidad_ociosa'])} hs",
        help="Franjas horarias con ocupación < 30%",
    )

    # ── Mapa de calor horario ──────────────────────────────────
    occ = _q(
        "SELECT hora, AVG(ocupacion) as ocupacion_prom, MAX(ocupacion) as pico "
        "FROM fact_ocupacion_horaria "
        "GROUP BY hora ORDER BY hora"
    )
    st.divider()
    st.markdown("##### ⏰ Ocupación por franja horaria")
    if not occ.empty:
        c1, c2 = st.columns(2)
        with c1:
            st.caption("Ocupación promedio por hora (%)")
            fig = plotly_bar(occ, x="hora", y="ocupacion_prom", color="#1E90FF")
            st.plotly_chart(fig, use_container_width=True)
        with c2:
            st.caption("Pico máximo registrado por hora (%)")
            fig = plotly_bar(occ, x="hora", y="pico", color="#f59e0b")
            st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("Sin registros de ocupación horaria. Se necesitan asistencias registradas para calcular este gráfico.")

    # ── Ocupación por día (última semana) ─────────────────────
    occ_hist = _q(
        "SELECT fecha, hora, ocupacion FROM fact_ocupacion_horaria "
        "ORDER BY fecha DESC, hora LIMIT 336"
    )
    st.divider()
    st.markdown("##### 📅 Ocupación promedio por día (últimas 2 semanas)")
    if not occ_hist.empty and "fecha" in occ_hist.columns:
        occ_hist["fecha"] = pd.to_datetime(occ_hist["fecha"])
        occ_dia = (
            occ_hist.groupby("fecha")["ocupacion"]
            .mean()
            .reset_index()
            .sort_values("fecha")
        )
        occ_dia["dia"] = occ_dia["fecha"].dt.strftime("%a %d/%m")
        fig = plotly_bar(occ_dia, x="dia", y="ocupacion", color="#22c55e")
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("Sin datos de ocupación diaria disponibles aún.")

    # ── Tendencia histórica de asistencia ─────────────────────
    st.divider()
    st.markdown("##### 📈 Tendencia histórica de asistencia")
    if len(hist) > 1:
        c1, c2 = st.columns(2)
        with c1:
            if "ratio_asistencia_activos" in hist.columns:
                st.caption("Ratio de asistencia histórico (%)")
                st.line_chart(
                    hist.set_index("fecha")[["ratio_asistencia_activos"]],
                    color=["#1E90FF"],
                )
        with c2:
            if "socios_que_asisten" in hist.columns:
                st.caption("Socios únicos que asistieron")
                st.area_chart(
                    hist.set_index("fecha")[["socios_que_asisten"]],
                    color=["#a855f7"],
                )
    else:
        st.info("Se necesitan al menos 2 registros históricos para mostrar la tendencia.")

    # ── Stats de clases grupales ───────────────────────────────
    cl = _q(
        "SELECT * FROM fact_clases_stats "
        "WHERE fecha=(SELECT MAX(fecha) FROM fact_clases_stats) "
        "ORDER BY ocupacion DESC"
    )
    st.divider()
    st.markdown("##### 🧘 Rendimiento de clases grupales")
    if not cl.empty:

        c1, c2 = st.columns(2)
        with c1:
            if "clase_nombre" in cl.columns and "ocupacion" in cl.columns:
                st.caption("Ocupación (%) por clase")
                fig = plotly_bar(cl, x="clase_nombre", y="ocupacion", color="#1E90FF")
                st.plotly_chart(fig, use_container_width=True)
        with c2:
            if all(c in cl.columns for c in ["clase_nombre", "asistencia_promedio", "capacidad"]):
                st.caption("Asistencia promedio vs capacidad total")
                fig = plotly_bar(
                    cl, x="clase_nombre", y="asistencia_promedio",
                    multi_y=["asistencia_promedio", "capacidad"],
                )
                st.plotly_chart(fig, use_container_width=True)

        cols_show = [
            c for c in ["clase_nombre", "asistencia_promedio", "capacidad", "ocupacion"]
            if c in cl.columns
        ]
        st.dataframe(
            cl[cols_show].rename(columns={
                "clase_nombre": "Clase",
                "asistencia_promedio": "Asistencia prom.",
                "capacidad": "Cupos totales",
                "ocupacion": "Ocupación (%)",
            }),
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("Sin datos de clases grupales. Se generan cuando hay reservas y asistencias registradas.")
