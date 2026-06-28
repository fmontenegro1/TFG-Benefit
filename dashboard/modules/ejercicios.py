"""Ejercicios y rutinas — Catálogo con video, armado de rutinas por plan."""
import streamlit as st
from modules.utils import render_video, DIF_BADGE


GRUPOS = [
    "pecho", "espalda", "hombros", "biceps", "triceps",
    "piernas", "gluteos", "abdominales", "cardio", "cuerpo_completo",
]
DIFICULTAD = ["principiante", "intermedio", "avanzado"]
DIAS = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"]


def show(api_get, api_post):
    tab_catalogo, tab_nuevo, tab_rutina, tab_ver = st.tabs([
        "📋 Catálogo",
        "➕ Nuevo ejercicio",
        "🏗️ Armar rutina",
        "👁️ Ver rutina",
    ])

    # ═══════════════════════════════════════════
    # CATÁLOGO DE EJERCICIOS
    # ═══════════════════════════════════════════
    with tab_catalogo:
        col1, col2 = st.columns([2.5, 1])
        with col1:
            search = st.text_input(
                "Buscar", placeholder="Press banca, sentadilla...",
                key="search_ej", label_visibility="collapsed",
            )
        with col2:
            grupo_filter = st.selectbox("Grupo", ["Todos"] + GRUPOS, key="grupo_filter")

        r = api_get("/api/ejercicios", params={"search": search} if search else None)
        if r and r.status_code == 200:
            ejercicios = r.json()
            if grupo_filter != "Todos":
                ejercicios = [e for e in ejercicios if e.get("grupo_muscular") == grupo_filter]

            if ejercicios:
                st.caption(f"{len(ejercicios)} ejercicios encontrados")
                cols = st.columns(3)
                for i, ej in enumerate(ejercicios):
                    with cols[i % 3]:
                        with st.container(border=True):
                            st.markdown(f"**{ej['nombre']}**")

                            grupo = ej.get("grupo_muscular", "")
                            dif = ej.get("dificultad", "")
                            badge_cls, emoji = DIF_BADGE.get(dif, ("badge-blue", ""))
                            st.markdown(
                                f'💪 {grupo} · <span class="badge {badge_cls}">{emoji} {dif}</span>',
                                unsafe_allow_html=True,
                            )

                            if ej.get("equipamiento"):
                                st.caption(f"🔧 {ej['equipamiento']}")

                            render_video(ej.get("video_url"), ej.get("video_archivo"))

                            if ej.get("descripcion"):
                                with st.expander("Ver instrucciones"):
                                    st.write(ej["descripcion"])
            else:
                st.info("No hay ejercicios cargados. Usá la pestaña 'Nuevo ejercicio' para agregar.")

    # ═══════════════════════════════════════════
    # NUEVO EJERCICIO
    # ═══════════════════════════════════════════
    with tab_nuevo:
        st.markdown("##### Cargar nuevo ejercicio")
        st.caption("Cargá un ejercicio con su video demostrativo (YouTube o archivo).")

        with st.form("form_ejercicio", clear_on_submit=True):
            col1, col2 = st.columns(2)
            with col1:
                nombre = st.text_input("Nombre *", placeholder="Press de banca plano")
                grupo = st.selectbox("Grupo muscular *", GRUPOS)
                dificultad = st.selectbox("Dificultad", DIFICULTAD, index=1)
                equipamiento = st.text_input("Equipamiento", placeholder="Barra, banco plano, discos")
            with col2:
                st.markdown("**Video demostrativo**")
                video_opcion = st.radio("Tipo", ["Link de YouTube / URL", "Subir archivo"], horizontal=True)
                if video_opcion == "Link de YouTube / URL":
                    video_url = st.text_input("URL del video", placeholder="https://youtube.com/watch?v=...")
                else:
                    video_url = None
                    st.file_uploader("Subir video", type=["mp4", "mov", "avi"])
                imagen_url = st.text_input("URL de imagen (opcional)")

            descripcion = st.text_area("Descripción / instrucciones", placeholder="Acostarse en el banco...")

            if st.form_submit_button("💾 Guardar ejercicio", type="primary", use_container_width=True):
                if not nombre.strip():
                    st.error("El nombre es obligatorio")
                else:
                    payload = {
                        "nombre": nombre.strip(),
                        "grupo_muscular": grupo,
                        "dificultad": dificultad,
                    }
                    if equipamiento.strip():
                        payload["equipamiento"] = equipamiento.strip()
                    if video_url and video_url.strip():
                        payload["video_url"] = video_url.strip()
                    if imagen_url and imagen_url.strip():
                        payload["imagen_url"] = imagen_url.strip()
                    if descripcion.strip():
                        payload["descripcion"] = descripcion.strip()

                    r = api_post("/api/ejercicios", json=payload)
                    if r and r.status_code == 201:
                        st.success(f"✅ '{nombre}' cargado")
                        st.balloons()
                    else:
                        st.error(f"Error: {r.json().get('detail', 'Error') if r else 'Sin conexión'}")

    # ═══════════════════════════════════════════
    # ARMAR RUTINA
    # ═══════════════════════════════════════════
    with tab_rutina:
        st.markdown("##### Asignar ejercicios a un plan por día")

        r_planes = api_get("/api/planes")
        r_ejercicios = api_get("/api/ejercicios")
        planes = r_planes.json() if r_planes and r_planes.status_code == 200 else []
        ejercicios = r_ejercicios.json() if r_ejercicios and r_ejercicios.status_code == 200 else []

        if not planes:
            st.warning("No hay planes creados.")
        elif not ejercicios:
            st.warning("No hay ejercicios cargados. Creá ejercicios primero.")
        else:
            plan = st.selectbox("Plan", planes, format_func=lambda p: p["nombre"], key="rutina_plan")

            with st.form("form_rutina"):
                dia = st.selectbox("Día de la semana", DIAS)
                ejercicio = st.selectbox(
                    "Ejercicio",
                    ejercicios,
                    format_func=lambda e: f"{e['nombre']} ({e['grupo_muscular']})",
                )
                col1, col2, col3 = st.columns(3)
                with col1:
                    series = st.number_input("Series", min_value=1, max_value=10, value=3)
                with col2:
                    reps = st.text_input("Repeticiones", value="12")
                with col3:
                    descanso = st.number_input("Descanso (seg)", min_value=15, max_value=300, value=60, step=15)

                notas = st.text_input("Notas", placeholder="Agarre supino, tempo 3-1-2...")

                if st.form_submit_button("➕ Agregar a la rutina", type="primary", use_container_width=True):
                    payload = {
                        "plan_id": plan["id"],
                        "ejercicio_id": ejercicio["id"],
                        "dia": dia,
                        "series": series,
                        "repeticiones": reps,
                        "descanso_seg": descanso,
                        "notas": notas if notas.strip() else None,
                    }
                    r = api_post("/api/ejercicios/rutina", json=payload)
                    if r and r.status_code == 201:
                        st.success(f"✅ {ejercicio['nombre']} agregado al {dia}")
                    else:
                        st.error(f"Error: {r.json().get('detail', 'Error') if r else 'Sin conexión'}")

    # ═══════════════════════════════════════════
    # VER RUTINA POR PLAN
    # ═══════════════════════════════════════════
    with tab_ver:
        st.markdown("##### Rutina de un plan")
        r_planes = api_get("/api/planes")
        planes = r_planes.json() if r_planes and r_planes.status_code == 200 else []

        if planes:
            plan = st.selectbox("Seleccionar plan", planes, format_func=lambda p: p["nombre"], key="ver_rutina_plan")
            r = api_get(f"/api/ejercicios/rutina/{plan['id']}")

            if r and r.status_code == 200:
                rutina = r.json()
                if rutina:
                    dias_orden = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"]
                    by_dia = {}
                    for item in rutina:
                        d = item.get("dia", "")
                        if d not in by_dia:
                            by_dia[d] = []
                        by_dia[d].append(item)

                    for dia in dias_orden:
                        if dia in by_dia:
                            st.markdown(f"##### 📅 {dia.capitalize()}")
                            for item in sorted(by_dia[dia], key=lambda x: x.get("orden", 0)):
                                ej = item.get("ejercicio", {})
                                with st.container(border=True):
                                    col1, col2 = st.columns([1, 2])
                                    with col1:
                                        render_video(ej.get("video_url"), ej.get("video_archivo"))
                                    with col2:
                                        st.markdown(f"**{ej.get('nombre', '?')}**")
                                        dif = ej.get("dificultad", "")
                                        badge_cls, emoji = DIF_BADGE.get(dif, ("badge-blue", ""))
                                        st.markdown(
                                            f'💪 {ej.get("grupo_muscular", "")} · '
                                            f'<span class="badge {badge_cls}">{emoji} {dif}</span>',
                                            unsafe_allow_html=True,
                                        )
                                        st.markdown(
                                            f"**{item.get('series', 3)} series × {item.get('repeticiones', '12')} reps** "
                                            f"· ⏱️ {item.get('descanso_seg', 60)}s descanso"
                                        )
                                        if item.get("notas"):
                                            st.caption(f"📝 {item['notas']}")
                                        if ej.get("descripcion"):
                                            with st.expander("Ver instrucciones"):
                                                st.write(ej["descripcion"])
                            st.markdown("")
                else:
                    st.info("Este plan no tiene ejercicios asignados todavía.")
        else:
            st.warning("No hay planes creados.")
