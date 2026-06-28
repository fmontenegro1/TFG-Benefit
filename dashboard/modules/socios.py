"""Gestión de socios — Listado con cards, alta y edición."""
import streamlit as st
from datetime import date


def show(api_get, api_post, api_put, api_delete):
    tab_list, tab_new, tab_edit = st.tabs(["📋 Listado", "➕ Nuevo socio", "✏️ Editar socio"])

    # ═══════════════════════════════════════════
    # LISTADO DE SOCIOS
    # ═══════════════════════════════════════════
    with tab_list:
        c1, c2 = st.columns([3, 1])
        with c1:
            search = st.text_input(
                "🔍 Buscar socio",
                placeholder="Nombre, DNI o email...",
                key="ss",
            )
        with c2:
            filtro = st.selectbox("Estado", ["Activos", "Todos", "Inactivos"], key="sf")

        params = {"size": 50, "page": 1}
        if search:
            params["search"] = search
        if filtro == "Activos":
            params["activo"] = True
        elif filtro == "Inactivos":
            params["activo"] = False

        r = api_get("/api/socios", params=params)
        if r and r.status_code == 200:
            data = r.json()
            items = data.get("items", [])

            st.markdown(
                f'<div style="color:#888892; font-size:13px; margin-bottom:12px;">'
                f'Mostrando <b style="color:#e8e8ec;">{len(items)}</b> de '
                f'<b style="color:#e8e8ec;">{data.get("total", 0)}</b> socios</div>',
                unsafe_allow_html=True,
            )

            if items:
                for s in items:
                    activo = s.get("activo", False)
                    badge_class = "badge-active" if activo else "badge-inactive"
                    badge_text = "Activo" if activo else "Baja"
                    origen = s.get("origen", "")
                    origen_display = f' · 📌 {origen}' if origen else ""

                    with st.container(border=True):
                        c1, c2, c3, c4 = st.columns([3, 1.5, 2, 1.5])
                        with c1:
                            st.markdown(f"**{s['nombre']}**")
                            st.caption(f"DNI: {s.get('dni', '—')}")
                        with c2:
                            st.caption(f"📧 {s.get('email', '—')}")
                        with c3:
                            st.caption(f"📅 Alta: {s.get('fecha_alta', '—')}{origen_display}")
                        with c4:
                            st.markdown(
                                f'<span class="badge {badge_class}">{badge_text}</span>',
                                unsafe_allow_html=True,
                            )
            else:
                st.info("No se encontraron socios con esos criterios.")

    # ═══════════════════════════════════════════
    # NUEVO SOCIO
    # ═══════════════════════════════════════════
    with tab_new:
        st.markdown("##### Registrar nuevo socio")
        with st.form("fn", clear_on_submit=True):
            c1, c2 = st.columns(2)
            with c1:
                nombre = st.text_input("Nombre completo *", placeholder="Juan Pérez")
                dni = st.text_input("DNI", placeholder="12345678")
                email = st.text_input("Email", placeholder="juan@mail.com")
                telefono = st.text_input("Teléfono", placeholder="3511234567")
            with c2:
                fecha_nac = st.date_input(
                    "Fecha de nacimiento",
                    value=None,
                    min_value=date(1940, 1, 1),
                    max_value=date.today(),
                )
                fecha_alta = st.date_input("Fecha de alta", value=date.today())
                origen = st.selectbox(
                    "¿Cómo llegó al gym?",
                    ["", "referido", "redes", "calle", "web", "otro"],
                )
                contacto = st.text_input("Contacto de emergencia")

            notas = st.text_area("Notas", placeholder="Observaciones, lesiones, etc...")

            if st.form_submit_button("💾 Guardar socio", type="primary", use_container_width=True):
                if not nombre.strip():
                    st.error("El nombre es obligatorio")
                else:
                    p = {"nombre": nombre.strip()}
                    if dni.strip():
                        p["dni"] = dni.strip()
                    if email.strip():
                        p["email"] = email.strip()
                    if telefono.strip():
                        p["telefono"] = telefono.strip()
                    if fecha_nac:
                        p["fecha_nacimiento"] = str(fecha_nac)
                    if fecha_alta:
                        p["fecha_alta"] = str(fecha_alta)
                    if origen:
                        p["origen"] = origen
                    if contacto.strip():
                        p["contacto_emergencia"] = contacto.strip()
                    if notas.strip():
                        p["notas"] = notas.strip()

                    r = api_post("/api/socios", json=p)
                    if r and r.status_code == 201:
                        st.success(f"✅ '{nombre}' registrado exitosamente")
                        st.balloons()
                    elif r:
                        st.error(r.json().get("detail", "Error al crear socio"))

    # ═══════════════════════════════════════════
    # EDITAR SOCIO
    # ═══════════════════════════════════════════
    with tab_edit:
        st.markdown("##### Editar datos o dar de baja")
        se = st.text_input("🔍 Buscar socio para editar", placeholder="Nombre o DNI...", key="se")

        if se:
            r = api_get("/api/socios", params={"search": se, "size": 10})
            if r and r.status_code == 200:
                items = r.json().get("items", [])
                if items:
                    sel = st.selectbox(
                        "Seleccionar socio",
                        items,
                        format_func=lambda s: f"{s['nombre']} (DNI: {s.get('dni', 'N/A')})",
                    )
                    if sel:
                        with st.form("fe"):
                            c1, c2 = st.columns(2)
                            with c1:
                                en = st.text_input("Nombre", value=sel["nombre"])
                                ed = st.text_input("DNI", value=sel.get("dni", ""))
                                ee = st.text_input("Email", value=sel.get("email", ""))
                            with c2:
                                et = st.text_input("Teléfono", value=sel.get("telefono", ""))
                                origenes = ["", "referido", "redes", "calle", "web", "otro"]
                                eo = st.selectbox(
                                    "Origen",
                                    origenes,
                                    index=origenes.index(sel.get("origen", "") or ""),
                                )

                            c1, c2 = st.columns(2)
                            with c1:
                                save = st.form_submit_button(
                                    "💾 Guardar cambios", type="primary", use_container_width=True
                                )
                            with c2:
                                delete = st.form_submit_button(
                                    "🗑️ Dar de baja", use_container_width=True
                                )

                            if save:
                                p = {}
                                if en.strip() != sel["nombre"]:
                                    p["nombre"] = en.strip()
                                if ed.strip() != (sel.get("dni") or ""):
                                    p["dni"] = ed.strip()
                                if ee.strip() != (sel.get("email") or ""):
                                    p["email"] = ee.strip()
                                if et.strip() != (sel.get("telefono") or ""):
                                    p["telefono"] = et.strip()
                                if p:
                                    r = api_put(f"/api/socios/{sel['id']}", json=p)
                                    if r and r.status_code == 200:
                                        st.success("✅ Datos actualizados")
                                else:
                                    st.info("No hay cambios para guardar")

                            if delete:
                                r = api_delete(f"/api/socios/{sel['id']}")
                                if r and r.status_code == 200:
                                    st.warning(f"⚠️ {sel['nombre']} dado de baja")
                else:
                    st.caption("No se encontraron resultados.")
