"""Gestión de usuarios — Crear, editar roles y desactivar cuentas (solo admin)."""
import streamlit as st

from modules.utils import detalle_error

ROLES = ["admin", "recepcionista", "entrenador", "socio"]

ROLE_BADGES = {
    "admin":        ("badge-inactive", "Admin"),
    "recepcionista":("badge-blue",     "Recepcionista"),
    "entrenador":   ("badge-active",   "Entrenador"),
    "socio":        ("badge-pending",  "Socio"),
}


def show(api_get, api_post, api_patch):
    tab_list, tab_new = st.tabs(["👥 Usuarios", "➕ Nuevo usuario"])

    # ═══════════════════════════════════════════
    # LISTADO
    # ═══════════════════════════════════════════
    with tab_list:
        r = api_get("/api/auth/usuarios")
        if not r or r.status_code != 200:
            st.error("No se pudo cargar la lista de usuarios.")
            return

        usuarios = r.json()
        if not usuarios:
            st.info("No hay usuarios registrados.")
            return

        st.markdown(
            f'<div style="color:#888892; font-size:13px; margin-bottom:12px;">'
            f'<b style="color:#e8e8ec;">{len(usuarios)}</b> usuarios registrados</div>',
            unsafe_allow_html=True,
        )

        for u in usuarios:
            badge_cls, badge_txt = ROLE_BADGES.get(u["rol"], ("badge-blue", u["rol"]))
            activo = u.get("activo", True)
            estado_cls = "badge-active" if activo else "badge-inactive"
            estado_txt = "Activo" if activo else "Inactivo"

            with st.container(border=True):
                c1, c2, c3, c4 = st.columns([3, 2, 1.5, 1.5])
                with c1:
                    st.markdown(f"**{u['nombre']}**")
                    st.caption(u["email"])
                with c2:
                    st.markdown(
                        f'<span class="badge {badge_cls}">{badge_txt}</span>',
                        unsafe_allow_html=True,
                    )
                with c3:
                    st.markdown(
                        f'<span class="badge {estado_cls}">{estado_txt}</span>',
                        unsafe_allow_html=True,
                    )
                with c4:
                    if st.button("✏️ Editar", key=f"edit_{u['id']}", use_container_width=True):
                        st.session_state["edit_usuario"] = u

        # ── Panel de edición ──────────────────────────────────
        if "edit_usuario" in st.session_state:
            sel = st.session_state["edit_usuario"]
            st.divider()
            st.markdown(f"##### Editando: **{sel['nombre']}**")

            with st.form("form_edit_usuario"):
                c1, c2 = st.columns(2)
                with c1:
                    nuevo_nombre = st.text_input("Nombre", value=sel["nombre"])
                    nuevo_rol = st.selectbox(
                        "Rol",
                        ROLES,
                        index=ROLES.index(sel["rol"]) if sel["rol"] in ROLES else 0,
                    )
                with c2:
                    nueva_pw = st.text_input(
                        "Nueva contraseña",
                        type="password",
                        placeholder="Dejar vacío para no cambiar",
                    )
                    activo = st.checkbox("Usuario activo", value=sel.get("activo", True))

                c1, c2 = st.columns(2)
                with c1:
                    guardar = st.form_submit_button(
                        "💾 Guardar cambios", type="primary", use_container_width=True
                    )
                with c2:
                    cancelar = st.form_submit_button("Cancelar", use_container_width=True)

                if guardar:
                    payload = {}
                    if nuevo_nombre.strip() != sel["nombre"]:
                        payload["nombre"] = nuevo_nombre.strip()
                    if nuevo_rol != sel["rol"]:
                        payload["rol"] = nuevo_rol
                    if activo != sel.get("activo", True):
                        payload["activo"] = activo
                    if nueva_pw.strip():
                        payload["password"] = nueva_pw.strip()

                    if payload:
                        rp = api_patch(f"/api/auth/usuarios/{sel['id']}", json=payload)
                        if rp and rp.status_code == 200:
                            st.success("✅ Usuario actualizado")
                            del st.session_state["edit_usuario"]
                            st.rerun()
                        else:
                            detail = rp.json().get("detail", "Error") if rp else "Sin respuesta"
                            st.error(f"Error: {detail}")
                    else:
                        st.info("No hay cambios para guardar.")

                if cancelar:
                    del st.session_state["edit_usuario"]
                    st.rerun()

    # ═══════════════════════════════════════════
    # NUEVO USUARIO
    # ═══════════════════════════════════════════
    with tab_new:
        st.markdown("##### Crear nuevo usuario")

        with st.form("form_nuevo_usuario", clear_on_submit=True):
            c1, c2 = st.columns(2)
            with c1:
                nombre = st.text_input("Nombre completo *", placeholder="Juan Pérez")
                email  = st.text_input("Email *", placeholder="juan@benefit.com")
            with c2:
                rol      = st.selectbox("Rol *", ROLES)
                password = st.text_input("Contraseña *", type="password", placeholder="Mínimo 8 caracteres")

            if st.form_submit_button("✅ Crear usuario", type="primary", use_container_width=True):
                if not nombre.strip() or not email.strip() or not password.strip():
                    st.error("Nombre, email y contraseña son obligatorios.")
                elif len(password) < 8:
                    st.error("La contraseña debe tener al menos 8 caracteres.")
                else:
                    rr = api_post(
                        "/api/auth/register",
                        json={
                            "nombre": nombre.strip(),
                            "email": email.strip(),
                            "password": password,
                            "rol": rol,
                        },
                    )
                    if rr and rr.status_code == 200:
                        st.success(f"✅ Usuario **{nombre}** creado con rol **{rol}**")
                        st.balloons()
                    elif rr:
                        st.error(detalle_error(rr, "Error al crear usuario"))
                    else:
                        st.error("Sin respuesta del servidor.")

        st.divider()
        st.markdown("##### Descripción de roles")
        st.markdown("""
| Rol | Acceso |
|---|---|
| **admin** | Todo: socios, membresías, pagos, usuarios, analítica, notificaciones |
| **recepcionista** | Socios, membresías, pagos, check-in, clases, notificaciones |
| **entrenador** | Socios (lectura), clases, ejercicios y rutinas |
| **socio** | Solo "Mi rutina" (vista del socio) |
        """)
