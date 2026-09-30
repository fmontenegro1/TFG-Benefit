"""Membresías y pagos — Crear membresías, ver pagos, registrar cobros."""
import streamlit as st
from datetime import date

METODOS_PAGO = ["efectivo", "transferencia", "debito", "credito", "mercadopago"]


def _detalle_error(r, defecto="Error"):
    """Mensaje legible a partir de la respuesta de la API (incluye errores 422 de Pydantic)."""
    if r is None:
        return "Sin respuesta del servidor"
    try:
        detail = r.json().get("detail", defecto)
    except Exception:
        return r.text or defecto
    if isinstance(detail, list):
        return "; ".join(str(d.get("msg", d)) for d in detail)
    return str(detail)


def show(api_get, api_post, api_patch):
    tab_m, tab_p, tab_np = st.tabs(["📋 Membresías", "💵 Pagos", "➕ Registrar pago"])

    # ═══════════════════════════════════════════
    # MEMBRESÍAS
    # ═══════════════════════════════════════════
    with tab_m:
        st.markdown("##### Crear nueva membresía")

        # Cargar socios y planes
        rs = api_get("/api/socios", params={"size": 200, "activo": True})
        rp = api_get("/api/planes")

        socios = []
        if rs and rs.status_code == 200:
            resp = rs.json()
            # FIX: Manejar tanto respuesta paginada como lista directa
            if isinstance(resp, dict):
                socios = resp.get("items", [])
            elif isinstance(resp, list):
                socios = resp

        planes = []
        if rp and rp.status_code == 200:
            resp = rp.json()
            planes = resp if isinstance(resp, list) else resp.get("items", [])

        if not socios:
            st.warning(
                "No hay socios activos registrados. "
                "Registrá socios desde la sección **Socios** primero."
            )
        elif not planes:
            st.warning(
                "No hay planes de membresía creados. "
                "Un administrador debe crear planes desde la API o el seed."
            )
        else:
            with st.form("fm"):
                socio = st.selectbox(
                    "Socio",
                    socios,
                    format_func=lambda s: f"{s['nombre']} (DNI: {s.get('dni', 'N/A')})",
                )
                plan = st.selectbox(
                    "Plan",
                    planes,
                    format_func=lambda p: f"{p['nombre']} — ${float(p['precio']):,.0f} / {p.get('duracion_dias', 30)}d",
                )
                fi = st.date_input("Fecha inicio", value=date.today())
                c1, c2 = st.columns(2)
                with c1:
                    precio = st.number_input(
                        "Precio pactado ($)",
                        value=float(plan["precio"]) if plan else 0,
                        step=500.0,
                    )
                with c2:
                    ar = st.checkbox("Renovación automática")

                if st.form_submit_button("✅ Crear membresía", type="primary", use_container_width=True):
                    r = api_post(
                        "/api/membresias",
                        json={
                            "socio_id": socio["id"],
                            "plan_id": plan["id"],
                            "fecha_inicio": str(fi),
                            "precio_pactado": precio,
                            "renovacion_auto": ar,
                        },
                    )
                    if r and r.status_code == 201:
                        st.success(f"✅ Membresía creada para {socio['nombre']}")
                    else:
                        detail = "Error desconocido"
                        if r:
                            try:
                                detail = r.json().get("detail", r.text)
                            except Exception:
                                detail = r.text
                        st.error(f"Error: {detail}")

        # ── Membresías activas ──
        st.divider()
        st.markdown("##### Membresías activas")

        socios_map = {str(s["id"]): s["nombre"] for s in socios} if socios else {}

        buscar_m = st.text_input(
            "🔍 Buscar socio",
            placeholder="Escribí el nombre del socio...",
            key="buscar_membresia",
        )

        r = api_get("/api/membresias", params={"estado": "activa"})
        if r and r.status_code == 200:
            membs = r.json()
            if isinstance(membs, dict):
                membs = membs.get("items", [])

            if buscar_m.strip():
                q = buscar_m.strip().lower()
                membs = [
                    m for m in membs
                    if q in socios_map.get(str(m.get("socio_id", "")), "").lower()
                ]

            if membs:
                for m in membs:
                    sid = str(m.get("socio_id", ""))
                    nombre_socio = socios_map.get(sid) or f"ID {sid[:8]}…"
                    with st.container(border=True):
                        c1, c2, c3, c4, c5 = st.columns([2, 2, 1.2, 1, 1.2])
                        with c1:
                            c1.markdown(f"**{nombre_socio}**")
                        with c2:
                            plan_nombre = (m.get("plan") or {}).get("nombre", "")
                            c2.caption(f"📅 {m['fecha_inicio']} → {m['fecha_fin']}  ·  {plan_nombre}")
                        with c3:
                            c3.markdown(f"**${float(m['precio_pactado']):,.0f}**")
                        with c4:
                            c4.markdown(
                                '<span class="badge badge-active">Vigente</span>',
                                unsafe_allow_html=True,
                            )
                        with c5:
                            if c5.button("🔄 Renovar", key=f"ren_{m['id']}"):
                                r_ren = api_patch(f"/api/membresias/{m['id']}/renovar")
                                if r_ren and r_ren.status_code == 200:
                                    st.success(f"Renovada hasta {r_ren.json()['fecha_fin']}")
                                    st.rerun()
                                else:
                                    st.error(_detalle_error(r_ren))
            else:
                msg = (
                    "No hay membresías que coincidan con la búsqueda."
                    if buscar_m.strip()
                    else "No hay membresías vigentes actualmente."
                )
                st.info(msg)
        else:
            st.caption("No se pudieron cargar las membresías.")

    # ═══════════════════════════════════════════
    # PAGOS
    # ═══════════════════════════════════════════
    with tab_p:
        st.markdown("##### Estado de pagos")

        # Cargar socios para mostrar nombres y habilitar búsqueda
        rs_p = api_get("/api/socios", params={"size": 200})
        socios_p = []
        if rs_p and rs_p.status_code == 200:
            resp_p = rs_p.json()
            socios_p = resp_p.get("items", []) if isinstance(resp_p, dict) else resp_p
        socios_map_p = {str(s["id"]): s["nombre"] for s in socios_p}

        c_f1, c_f2 = st.columns([1, 2])
        with c_f1:
            filtro = st.selectbox("Estado", ["Todos", "pendiente", "pagado", "vencido"])
        with c_f2:
            buscar_p = st.text_input(
                "🔍 Buscar socio",
                placeholder="Nombre del socio...",
                key="buscar_pago",
            )

        params = {} if filtro == "Todos" else {"estado": filtro}

        r = api_get("/api/pagos", params=params)
        if r and r.status_code == 200:
            pagos = r.json()
            if isinstance(pagos, dict):
                pagos = pagos.get("items", [])

            if buscar_p.strip():
                q = buscar_p.strip().lower()
                pagos = [
                    p for p in pagos
                    if q in socios_map_p.get(str(p.get("socio_id", "")), "").lower()
                ]

            if pagos:
                for p in pagos:
                    estado = p["estado"]
                    nombre_p = socios_map_p.get(str(p.get("socio_id", ""))) or f"ID {str(p.get('socio_id', ''))[:8]}…"
                    badge_map = {
                        "pagado": "badge-active",
                        "pendiente": "badge-pending",
                        "vencido": "badge-inactive",
                    }
                    with st.container(border=True):
                        c1, c2, c3, c4, c5, c6 = st.columns([2, 1.3, 1.5, 1.2, 1.5, 1.5])
                        c1.markdown(f"**{nombre_p}**")
                        c2.markdown(f"**${float(p['monto']):,.0f}**")
                        c3.caption(f"Vence: {p['fecha_vencimiento']}")
                        c4.markdown(
                            f'<span class="badge {badge_map.get(estado, "badge-blue")}">{estado}</span>',
                            unsafe_allow_html=True,
                        )
                        if estado in ("pendiente", "vencido"):
                            metodo_cobro = c5.selectbox(
                                "Método", METODOS_PAGO, key=f"met_{p['id']}", label_visibility="collapsed"
                            )
                            if c6.button("✅ Marcar pagado", key=f"py_{p['id']}"):
                                r2 = api_patch(
                                    f"/api/pagos/{p['id']}",
                                    json={
                                        "estado": "pagado",
                                        "fecha_pago": str(date.today()),
                                        "metodo_pago": metodo_cobro,
                                    },
                                )
                                if r2 and r2.status_code == 200:
                                    st.rerun()
                                else:
                                    st.error(_detalle_error(r2))
                        elif p.get("metodo_pago"):
                            c5.caption(f"💳 {p['metodo_pago']}")
            else:
                msg = (
                    "No hay pagos que coincidan con la búsqueda."
                    if buscar_p.strip()
                    else "No hay pagos con ese filtro."
                )
                st.info(msg)

    # ═══════════════════════════════════════════
    # REGISTRAR PAGO
    # ═══════════════════════════════════════════
    with tab_np:
        st.markdown("##### Registrar pago manual")
        rs = api_get("/api/socios", params={"size": 200, "activo": True})
        socios = []
        if rs and rs.status_code == 200:
            resp = rs.json()
            socios = resp.get("items", []) if isinstance(resp, dict) else resp

        if socios:
            with st.form("fp"):
                socio = st.selectbox(
                    "Socio",
                    socios,
                    format_func=lambda s: s["nombre"],
                    key="ps",
                )
                c1, c2 = st.columns(2)
                with c1:
                    monto = st.number_input("Monto ($)", min_value=1.0, value=14000.0, step=500.0)
                    metodo = st.selectbox("Método de pago", METODOS_PAGO)
                with c2:
                    fv = st.date_input("Fecha vencimiento", value=date.today())
                    concepto = st.text_input("Concepto", value="Membresía mensual")

                pagado = st.checkbox("Ya está pagado", value=True)

                if st.form_submit_button("💾 Registrar pago", type="primary", use_container_width=True):
                    r = api_post(
                        "/api/pagos",
                        json={
                            "socio_id": socio["id"],
                            "monto": monto,
                            "fecha_vencimiento": str(fv),
                            "estado": "pagado" if pagado else "pendiente",
                            "metodo_pago": metodo if pagado else None,
                            "concepto": concepto,
                        },
                    )
                    if r and r.status_code == 201:
                        st.success(f"✅ ${monto:,.0f} registrado para {socio['nombre']}")
                    else:
                        st.error(f"Error al registrar el pago: {_detalle_error(r)}")
        else:
            st.warning("No hay socios registrados para registrar pagos.")
