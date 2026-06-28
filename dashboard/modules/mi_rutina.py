"""
Mi rutina — Vista para el rol 'socio'.
El socio solo ve la rutina de ejercicios asociada a su plan activo, con videos.
"""
import streamlit as st
from modules.utils import render_video, DIF_BADGE


def show(api_get):
    user = st.session_state.get("user", {})
    nombre = user.get("nombre", "Socio")

    st.markdown(
        f'<div style="color:#888892; font-size:14px; margin-bottom:20px;">'
        f'Hola <b style="color:#e8e8ec;">{nombre}</b>, acá podés ver tu rutina de ejercicios.</div>',
        unsafe_allow_html=True,
    )

    # Obtener la membresía activa del socio
    # Primero necesitamos el socio_id vinculado al usuario
    # Como el socio está vinculado por usuario_id, buscamos por email
    user_email = user.get("email", "")

    # Buscar el socio por email
    rs = api_get("/api/socios", params={"search": user_email, "size": 5})
    socio = None
    if rs and rs.status_code == 200:
        resp = rs.json()
        items = resp.get("items", []) if isinstance(resp, dict) else resp
        if items:
            socio = items[0]

    if not socio:
        # Intentar con nombre
        rs = api_get("/api/socios", params={"search": nombre, "size": 5})
        if rs and rs.status_code == 200:
            resp = rs.json()
            items = resp.get("items", []) if isinstance(resp, dict) else resp
            if items:
                socio = items[0]

    if not socio:
        st.info(
            "No se encontró un perfil de socio vinculado a tu cuenta. "
            "Consultá con recepción para que vinculen tu usuario."
        )
        return

    # Buscar membresía activa
    rm = api_get("/api/membresias", params={"socio_id": socio["id"], "estado": "activa"})
    membresias = []
    if rm and rm.status_code == 200:
        membresias = rm.json()
        if isinstance(membresias, dict):
            membresias = membresias.get("items", [])

    if not membresias:
        st.warning("No tenés una membresía activa. Consultá con recepción para renovar.")
        return

    membresia = membresias[0]
    plan_id = membresia.get("plan_id")

    # Info de la membresía
    st.markdown(
        f'<div style="background:#111113; border:1px solid #2a2a2e; border-left:4px solid #1E90FF; '
        f'border-radius:12px; padding:16px; margin-bottom:20px;">'
        f'<div style="color:#888892; font-size:12px; text-transform:uppercase; letter-spacing:0.8px;">Tu plan</div>'
        f'<div style="color:#e8e8ec; font-size:18px; font-weight:700; margin-top:4px;">'
        f'Membresía activa · {membresia["fecha_inicio"]} → {membresia["fecha_fin"]}</div></div>',
        unsafe_allow_html=True,
    )

    # Cargar rutina del plan
    r = api_get(f"/api/ejercicios/rutina/{plan_id}")
    if r and r.status_code == 200:
        rutina = r.json()

        if not rutina:
            st.info("Tu plan todavía no tiene ejercicios asignados. Consultá con tu entrenador.")
            return

        dias_orden = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"]
        dias_display = {
            "lunes": "Lunes", "martes": "Martes", "miercoles": "Miércoles",
            "jueves": "Jueves", "viernes": "Viernes", "sabado": "Sábado", "domingo": "Domingo",
        }

        by_dia = {}
        for item in rutina:
            d = item.get("dia", "")
            if d not in by_dia:
                by_dia[d] = []
            by_dia[d].append(item)

        # Tabs por día
        dias_con_rutina = [d for d in dias_orden if d in by_dia]
        if dias_con_rutina:
            tabs = st.tabs([f"📅 {dias_display.get(d, d)}" for d in dias_con_rutina])

            for tab, dia in zip(tabs, dias_con_rutina):
                with tab:
                    items = sorted(by_dia[dia], key=lambda x: x.get("orden", 0))
                    for item in items:
                        ej = item.get("ejercicio", {})
                        with st.container(border=True):
                            col1, col2 = st.columns([1, 2])
                            with col1:
                                render_video(ej.get("video_url"), ej.get("video_archivo"))
                            with col2:
                                st.markdown(f"### {ej.get('nombre', '?')}")
                                dif = ej.get("dificultad", "")
                                badge_cls, emoji = DIF_BADGE.get(dif, ("badge-blue", ""))
                                st.markdown(
                                    f'💪 {ej.get("grupo_muscular", "")} · '
                                    f'<span class="badge {badge_cls}">{emoji} {dif}</span>',
                                    unsafe_allow_html=True,
                                )

                                st.markdown("")
                                st.markdown(
                                    f"**{item.get('series', 3)} series × {item.get('repeticiones', '12')} reps** "
                                    f"· ⏱️ {item.get('descanso_seg', 60)}s descanso"
                                )

                                if item.get("notas"):
                                    st.caption(f"📝 {item['notas']}")

                                if ej.get("descripcion"):
                                    with st.expander("Ver instrucciones detalladas"):
                                        st.write(ej["descripcion"])

                                if ej.get("equipamiento"):
                                    st.caption(f"🔧 Equipamiento: {ej['equipamiento']}")
    else:
        st.error("Error al cargar tu rutina. Intentá de nuevo más tarde.")
