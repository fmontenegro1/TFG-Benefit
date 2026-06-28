"""Clases y reservas — Programar clases, ver horarios, reservar cupos."""
import streamlit as st
from datetime import date, time

DIAS = {0: "Lunes", 1: "Martes", 2: "Miércoles", 3: "Jueves", 4: "Viernes", 5: "Sábado", 6: "Domingo"}


def show(api_get, api_post, api_patch):
    tab_c, tab_n, tab_r = st.tabs(["📋 Clases", "➕ Nueva clase", "🎫 Reservar"])

    # ═══════════════════════════════════════════
    # LISTADO DE CLASES
    # ═══════════════════════════════════════════
    with tab_c:
        r = api_get("/api/clases")
        if r and r.status_code == 200:
            clases = r.json()
            if clases:
                # Agrupar por día
                by_dia = {}
                for c in clases:
                    d = c.get("dia_semana", 0)
                    if d not in by_dia:
                        by_dia[d] = []
                    by_dia[d].append(c)

                for dia_num in sorted(by_dia.keys()):
                    dia_nombre = DIAS.get(dia_num, "?")
                    st.markdown(f"##### 📅 {dia_nombre}")

                    cols = st.columns(min(len(by_dia[dia_num]), 3))
                    for i, c in enumerate(by_dia[dia_num]):
                        with cols[i % len(cols)]:
                            with st.container(border=True):
                                st.markdown(f"**{c['nombre']}**")
                                st.caption(
                                    f"🕐 {c['hora_inicio']} — {c['hora_fin']}  ·  "
                                    f"👥 {c['capacidad']} cupos"
                                )
                    st.markdown("")
            else:
                st.info("No hay clases programadas. Creá una desde la pestaña 'Nueva clase'.")

    # ═══════════════════════════════════════════
    # NUEVA CLASE
    # ═══════════════════════════════════════════
    with tab_n:
        st.markdown("##### Programar nueva clase")
        with st.form("fc"):
            nombre = st.text_input("Nombre de la clase", placeholder="Spinning, Yoga, Funcional...")
            c1, c2, c3 = st.columns(3)
            with c1:
                dia = st.selectbox("Día", list(DIAS.values()))
                dia_n = list(DIAS.values()).index(dia)
            with c2:
                hi = st.time_input("Hora inicio", value=time(18, 0))
            with c3:
                hf = st.time_input("Hora fin", value=time(19, 0))

            cap = st.number_input("Capacidad máxima", min_value=1, max_value=100, value=20)

            if st.form_submit_button("✅ Crear clase", type="primary", use_container_width=True):
                if nombre.strip():
                    r = api_post(
                        "/api/clases",
                        json={
                            "nombre": nombre.strip(),
                            "dia_semana": dia_n,
                            "hora_inicio": hi.strftime("%H:%M"),
                            "hora_fin": hf.strftime("%H:%M"),
                            "capacidad": cap,
                        },
                    )
                    if r and r.status_code == 201:
                        st.success(f"✅ Clase '{nombre}' creada")
                else:
                    st.error("El nombre es obligatorio")

    # ═══════════════════════════════════════════
    # RESERVAR CUPO
    # ═══════════════════════════════════════════
    with tab_r:
        st.markdown("##### Reservar cupo en una clase")
        rs = api_get("/api/socios", params={"size": 200, "activo": True})
        rc = api_get("/api/clases")

        socios = []
        if rs and rs.status_code == 200:
            resp = rs.json()
            socios = resp.get("items", []) if isinstance(resp, dict) else resp

        clases = rc.json() if rc and rc.status_code == 200 else []

        if socios and clases:
            with st.form("fr"):
                socio = st.selectbox("Socio", socios, format_func=lambda s: s["nombre"])
                clase = st.selectbox(
                    "Clase",
                    clases,
                    format_func=lambda c: f"{c['nombre']} — {DIAS.get(c['dia_semana'], '?')} {c['hora_inicio']}",
                )
                fecha = st.date_input("Fecha de la clase", value=date.today())

                if st.form_submit_button("🎫 Confirmar reserva", type="primary", use_container_width=True):
                    r = api_post(
                        "/api/clases/reservar",
                        json={
                            "socio_id": socio["id"],
                            "clase_id": clase["id"],
                            "fecha": str(fecha),
                        },
                    )
                    if r and r.status_code == 201:
                        st.success("✅ Reserva confirmada")
                    elif r and r.status_code == 400:
                        st.error(r.json().get("detail", "Sin cupo disponible"))
                    elif r:
                        st.error("Error al reservar")
        else:
            if not socios:
                st.warning("No hay socios activos para reservar.")
            if not clases:
                st.warning("No hay clases programadas.")
