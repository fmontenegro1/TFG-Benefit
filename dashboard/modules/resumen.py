"""Resumen general — Dashboard principal con KPIs y métricas."""
import streamlit as st
import pandas as pd
from modules.duckdb_helper import query as _q


def _metric_card(label, value, icon="📊", color="#1E90FF"):
    """Genera HTML para una metric card estilizada."""
    return f"""
    <div style="background:#111113; border:1px solid #2a2a2e; border-radius:14px; padding:20px;
         border-left:4px solid {color}; transition:all 0.2s ease;">
        <div style="font-size:12px; color:#888892; text-transform:uppercase; letter-spacing:0.8px;
             font-weight:500; margin-bottom:8px;">{icon} {label}</div>
        <div style="font-size:28px; font-weight:700; color:#e8e8ec;">{value}</div>
    </div>
    """


def show(api_get):
    # Datos básicos del API
    r = api_get("/api/socios", params={"size": 1})
    total_socios = r.json().get("total", 0) if r and r.status_code == 200 else 0

    r2 = api_get("/api/pagos", params={"estado": "pendiente"})
    pagos_pend = len(r2.json()) if r2 and r2.status_code == 200 else 0

    r3 = api_get("/api/membresias", params={"estado": "activa"})
    memb_activas = len(r3.json()) if r3 and r3.status_code == 200 else 0

    r4 = api_get("/api/clases")
    clases_prog = len(r4.json()) if r4 and r4.status_code == 200 else 0

    # KPIs del ETL (si están disponibles)
    kpis = _q("SELECT * FROM fact_kpis_diarios ORDER BY fecha DESC LIMIT 1")

    if kpis.empty:
        # ── Vista básica (sin ETL) ──
        st.markdown("##### Métricas generales")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Socios registrados", total_socios)
        c2.metric("Pagos pendientes", pagos_pend)
        c3.metric("Membresías activas", memb_activas)
        c4.metric("Clases programadas", clases_prog)

        st.info(
            "💡 Los KPIs analíticos (churn, retención, LTV, etc.) se calculan al ejecutar "
            "el pipeline ETL. Ejecutá `cd etl && python -m pipeline.main` para generarlos."
        )

        # Últimos pagos
        st.markdown("##### Últimos pagos registrados")
        rp = api_get("/api/pagos")
        if rp and rp.status_code == 200:
            pagos = rp.json()[:8]
            if pagos:
                for p in pagos:
                    estado = p["estado"]
                    color_map = {"pagado": "#22c55e", "pendiente": "#f59e0b", "vencido": "#ef4444"}
                    badge_map = {"pagado": "badge-active", "pendiente": "badge-pending", "vencido": "badge-inactive"}
                    with st.container(border=True):
                        c1, c2, c3, c4 = st.columns([2, 1.5, 1.5, 1.5])
                        c1.markdown(f"**${float(p['monto']):,.0f}**")
                        c2.caption(f"Vence: {p['fecha_vencimiento']}")
                        c3.caption(p.get("concepto", "—"))
                        c4.markdown(
                            f'<span class="badge {badge_map.get(estado, "badge-blue")}">{estado}</span>',
                            unsafe_allow_html=True,
                        )
            else:
                st.caption("No hay pagos registrados.")
    else:
        # ── Vista completa con KPIs del ETL ──
        k = kpis.iloc[0]

        # Fila 1: KPIs principales
        c1, c2, c3, c4, c5, c6 = st.columns(6)
        c1.metric("Socios activos", int(k.get("socios_activos", 0)))
        c2.metric("🔴 Riesgo alto", int(k.get("socios_riesgo_alto", 0)))
        c3.metric("🟡 Riesgo medio", int(k.get("socios_riesgo_medio", 0)))
        c4.metric("🟢 Riesgo bajo", int(k.get("socios_riesgo_bajo", 0)))
        c5.metric("Churn mensual", f"{k.get('tasa_churn_mensual', 0):.1%}")
        c6.metric("MRR", f"${k.get('mrr', 0):,.0f}")

        st.divider()

        # Fila 2: Financieros + Retención
        c1, c2 = st.columns(2)
        with c1:
            st.markdown("##### 💰 Financiero")
            m1, m2, m3 = st.columns(3)
            m1.metric("LTV promedio", f"${k.get('ltv_promedio', 0):,.0f}")
            m2.metric("Ticket promedio", f"${k.get('ticket_promedio', 0):,.0f}")
            m3.metric("Morosidad", f"{k.get('tasa_morosidad', 0):.0%}")

        with c2:
            st.markdown("##### 📈 Retención")
            m1, m2, m3 = st.columns(3)
            m1.metric("Retención", f"{k.get('tasa_retencion', 0):.1%}")
            m2.metric("Margen operativo", f"{k.get('margen_operativo', 0):.0%}")
            m3.metric("Ingresos en riesgo", f"${k.get('ingresos_en_riesgo', 0):,.0f}")

        # Gráficos de tendencia
        hist = _q("SELECT * FROM fact_kpis_diarios ORDER BY fecha")
        if len(hist) > 1:
            st.divider()
            st.markdown("##### 📉 Tendencias")
            c1, c2 = st.columns(2)
            with c1:
                st.caption("Tasa de churn mensual")
                st.line_chart(hist.set_index("fecha")["tasa_churn_mensual"])
            with c2:
                st.caption("Socios en riesgo")
                st.area_chart(hist.set_index("fecha")["socios_en_riesgo"])
