"""Notificaciones WhatsApp — Envío de mensajes via Twilio API."""
import streamlit as st
import re
import json
import os
from pathlib import Path
from datetime import date, timedelta

# Archivo local donde se persisten las credenciales de Twilio entre reinicios
_CONFIG_PATH = Path(__file__).parent / ".twilio_config.json"


def _load_twilio_config():
    """Carga credenciales desde el archivo local o variables de entorno al iniciar."""
    if st.session_state.get("_twilio_loaded"):
        return
    st.session_state["_twilio_loaded"] = True

    # Leer desde archivo persistido primero, luego .env
    if _CONFIG_PATH.exists():
        try:
            cfg = json.loads(_CONFIG_PATH.read_text("utf-8"))
            if cfg.get("sid") and not st.session_state.get("twilio_sid"):
                st.session_state["twilio_sid"] = cfg["sid"]
                st.session_state["twilio_token"] = cfg.get("token", "")
                st.session_state["twilio_from"] = cfg.get("from_num", "whatsapp:+14155238886")
            return
        except Exception:
            pass

    # Fallback a variables de entorno
    sid_env = os.getenv("TWILIO_ACCOUNT_SID", "")
    if sid_env and not st.session_state.get("twilio_sid"):
        st.session_state["twilio_sid"] = sid_env
        st.session_state["twilio_token"] = os.getenv("TWILIO_AUTH_TOKEN", "")
        st.session_state["twilio_from"] = os.getenv("TWILIO_WHATSAPP_FROM", "whatsapp:+14155238886")


def _save_twilio_config(sid: str, token: str, from_num: str) -> bool:
    """Persiste las credenciales en archivo local para que sobrevivan reinicios."""
    try:
        _CONFIG_PATH.write_text(
            json.dumps({"sid": sid, "token": token, "from_num": from_num}, indent=2),
            encoding="utf-8",
        )
        return True
    except Exception as e:
        st.warning(f"No se pudo guardar la configuración en disco: {e}")
        return False


def _normalizar_tel_arg(tel: str) -> str:
    """Convierte cualquier formato de teléfono argentino a 10 dígitos sin prefijo."""
    digits = re.sub(r"\D", "", tel)
    # Quitar prefijo internacional si ya viene incluido
    if digits.startswith("549") and len(digits) >= 12:
        digits = digits[3:]
    elif digits.startswith("54") and len(digits) >= 11:
        digits = digits[2:]
    # Quitar 0 inicial de discado nacional
    if digits.startswith("0") and len(digits) == 11:
        digits = digits[1:]
    return digits


def _wa_number(tel: str) -> str:
    """Devuelve el número en formato WhatsApp E.164 para Argentina: whatsapp:+549XXXXXXXXXX"""
    return f"whatsapp:+549{_normalizar_tel_arg(tel)}"


# Plantillas predefinidas de mensajes
PLANTILLAS = {
    "bienvenida": {
        "nombre": "🎉 Bienvenida",
        "mensaje": (
            "¡Hola {nombre}! 👋 Bienvenido/a a *BENEFIT Centro de Entrenamiento*. "
            "Estamos felices de tenerte. Tu plan *{plan}* está activo. "
            "¡Nos vemos en el gym! 💪"
        ),
    },
    "pago_vencido": {
        "nombre": "💳 Pago vencido",
        "mensaje": (
            "Hola {nombre}, te recordamos que tenés un pago pendiente de *${monto}* "
            "con vencimiento el {fecha_vencimiento}. "
            "Podés acercarte a recepción o transferir a nuestra cuenta. "
            "¡Gracias! — BENEFIT"
        ),
    },
    "membresia_por_vencer": {
        "nombre": "⏰ Membresía por vencer",
        "mensaje": (
            "Hola {nombre}, tu membresía vence el *{fecha_fin}*. "
            "Renová a tiempo para no perder tu lugar. "
            "Consultanos por los planes disponibles. — BENEFIT 💪"
        ),
    },
    "inactividad": {
        "nombre": "👋 Te extrañamos",
        "mensaje": (
            "¡Hola {nombre}! Hace {dias_sin_asistir} días que no venís al gym. "
            "Te esperamos de vuelta, ¡tu cuerpo te lo va a agradecer! "
            "— BENEFIT Centro de Entrenamiento 💪"
        ),
    },
    "personalizado": {
        "nombre": "✏️ Mensaje personalizado",
        "mensaje": "",
    },
}


def show(api_get, api_post):
    _load_twilio_config()

    tab_enviar, tab_masivo, tab_config = st.tabs([
        "📲 Enviar mensaje",
        "📢 Envío masivo",
        "⚙️ Configuración Twilio",
    ])

    # ═══════════════════════════════════════════
    # ENVIAR MENSAJE INDIVIDUAL
    # ═══════════════════════════════════════════
    with tab_enviar:
        st.markdown("##### Enviar notificación WhatsApp")

        rs = api_get("/api/socios", params={"size": 200, "activo": True})
        socios = []
        if rs and rs.status_code == 200:
            resp = rs.json()
            socios = resp.get("items", []) if isinstance(resp, dict) else resp

        if not socios:
            st.warning("No hay socios registrados.")
            return

        c1, c2 = st.columns([2, 1])
        with c1:
            socio = st.selectbox(
                "Seleccionar socio",
                socios,
                format_func=lambda s: f"{s['nombre']} — Tel: {s.get('telefono', 'sin teléfono')}",
            )
        with c2:
            plantilla_key = st.selectbox(
                "Plantilla",
                list(PLANTILLAS.keys()),
                format_func=lambda k: PLANTILLAS[k]["nombre"],
            )

        plantilla = PLANTILLAS[plantilla_key]
        telefono = socio.get("telefono", "") if socio else ""

        if not telefono:
            st.warning(f"⚠️ {socio['nombre']} no tiene teléfono registrado.")

        # Construir mensaje con variables
        mensaje_base = plantilla["mensaje"]
        variables = {
            "nombre": socio["nombre"] if socio else "",
            "plan": "Musculación",
            "monto": "14,000",
            "fecha_vencimiento": str(date.today()),
            "fecha_fin": str(date.today() + timedelta(days=5)),
            "dias_sin_asistir": "7",
        }

        if plantilla_key == "personalizado":
            mensaje = st.text_area(
                "Mensaje",
                placeholder="Escribí tu mensaje personalizado...",
                height=120,
            )
        else:
            try:
                mensaje_preview = mensaje_base.format(**variables)
            except (KeyError, IndexError):
                mensaje_preview = mensaje_base
            mensaje = st.text_area("Mensaje (podés editar)", value=mensaje_preview, height=120)

        st.markdown(
            f'<div style="background:#111113; border:1px solid #2a2a2e; border-radius:12px; padding:16px; margin:10px 0;">'
            f'<div style="font-size:11px; color:#888; margin-bottom:8px;">VISTA PREVIA</div>'
            f'<div style="color:#e8e8ec; white-space:pre-wrap;">{mensaje}</div></div>',
            unsafe_allow_html=True,
        )

        c1, c2 = st.columns([1, 2])
        with c1:
            enviar = st.button(
                "📲 Enviar WhatsApp",
                type="primary",
                use_container_width=True,
                disabled=not telefono,
            )
        with c2:
            if not telefono:
                st.caption("⚠️ Este socio no tiene teléfono. Editalo en la sección Socios.")

        if enviar:
            sid = st.session_state.get("twilio_sid") or os.getenv("TWILIO_ACCOUNT_SID", "")
            token = st.session_state.get("twilio_token") or os.getenv("TWILIO_AUTH_TOKEN", "")
            from_num = (
                st.session_state.get("twilio_from")
                or os.getenv("TWILIO_WHATSAPP_FROM", "whatsapp:+14155238886")
            )

            if not sid or not token:
                st.error(
                    "⚠️ Twilio no está configurado. Agregá las credenciales en "
                    "la pestaña **Configuración Twilio** o en el archivo `.env`."
                )
            elif not mensaje.strip():
                st.warning("El mensaje no puede estar vacío.")
            else:
                wa_to = _wa_number(telefono)
                st.caption(f"📱 Enviando a: `{wa_to}`")
                with st.spinner("Enviando mensaje..."):
                    try:
                        import time
                        from twilio.rest import Client
                        client = Client(sid, token)
                        msg = client.messages.create(
                            body=mensaje,
                            from_=from_num,
                            to=wa_to,
                        )
                        # Esperar 3 segundos y verificar estado real
                        time.sleep(3)
                        msg_status = client.messages(msg.sid).fetch()
                        estado = msg_status.status  # queued/sent/delivered/failed/undelivered

                        if estado in ("delivered", "read"):
                            st.success(f"✅ Mensaje **entregado** a {socio['nombre']} ({wa_to})")
                        elif estado in ("failed", "undelivered"):
                            code = msg_status.error_code
                            st.error(
                                f"❌ Twilio aceptó el envío pero WhatsApp **no entregó** el mensaje.\n\n"
                                f"**Estado:** `{estado}` · **Código:** `{code}`\n\n"
                                f"Causas frecuentes:\n"
                                f"- El destinatario no se unió al **Sandbox** de Twilio "
                                f"(debe enviar `join <palabra>` al número de sandbox)\n"
                                f"- El número `{wa_to}` no tiene WhatsApp activo\n"
                                f"- Estás usando el sandbox pero el destinatario no está registrado"
                            )
                        else:
                            st.info(
                                f"📤 Mensaje enviado (SID: `{msg.sid}`) · Estado: **{estado}**\n\n"
                                f"Si no llega en unos minutos, verificá el número `{wa_to}` "
                                f"y que el destinatario esté registrado en el Sandbox de Twilio."
                            )
                    except ImportError:
                        st.error("El paquete `twilio` no está instalado. Ejecutá: `pip install twilio`")
                    except Exception as e:
                        st.error(f"Error al enviar: {e}")

    # ═══════════════════════════════════════════
    # ENVÍO MASIVO
    # ═══════════════════════════════════════════
    with tab_masivo:
        st.markdown("##### Envío masivo de notificaciones")
        st.caption("Enviá el mismo mensaje a un grupo de socios filtrado.")

        tipo_envio = st.selectbox(
            "Tipo de envío",
            [
                "Pagos vencidos → Recordatorio de pago",
                "Membresías por vencer (próximos 7 días)",
                "Socios inactivos (>15 días sin asistir)",
                "Todos los socios activos",
            ],
        )

        plantilla_masiva = st.selectbox(
            "Plantilla para el mensaje",
            [k for k in PLANTILLAS.keys() if k != "personalizado"],
            format_func=lambda k: PLANTILLAS[k]["nombre"],
        )

        # Construir lista de destinatarios
        destinatarios = []  # lista de dicts: {nombre, telefono, variables}

        if "vencidos" in tipo_envio.lower():
            r_pagos = api_get("/api/pagos", params={"estado": "vencido"})
            if r_pagos and r_pagos.status_code == 200:
                pagos = r_pagos.json()
                # Obtener datos de socios para enriquecer
                rs_s = api_get("/api/socios", params={"size": 200, "activo": True})
                socios_map = {}
                if rs_s and rs_s.status_code == 200:
                    resp = rs_s.json()
                    lista = resp.get("items", []) if isinstance(resp, dict) else resp
                    socios_map = {s["id"]: s for s in lista}
                vistos = set()
                for pago in pagos:
                    sid = pago.get("socio_id")
                    if sid in vistos:
                        continue
                    vistos.add(sid)
                    socio = socios_map.get(sid, {})
                    tel = socio.get("telefono", "")
                    if tel:
                        destinatarios.append({
                            "nombre": socio.get("nombre", "Socio"),
                            "telefono": tel,
                            "variables": {
                                "nombre": socio.get("nombre", "Socio"),
                                "monto": f"{pago.get('monto', '0'):,.0f}",
                                "fecha_vencimiento": str(pago.get("fecha_vencimiento", "")),
                            },
                        })

        elif "membresías" in tipo_envio.lower() or "membresias" in tipo_envio.lower():
            limite = str(date.today() + timedelta(days=7))
            r_mems = api_get("/api/membresias", params={"estado": "activa"})
            if r_mems and r_mems.status_code == 200:
                mems = r_mems.json()
                rs_s = api_get("/api/socios", params={"size": 200, "activo": True})
                socios_map = {}
                if rs_s and rs_s.status_code == 200:
                    resp = rs_s.json()
                    lista = resp.get("items", []) if isinstance(resp, dict) else resp
                    socios_map = {s["id"]: s for s in lista}
                for m in mems:
                    fecha_fin = m.get("fecha_fin", "")
                    if fecha_fin and fecha_fin <= limite:
                        socio = socios_map.get(m.get("socio_id"), {})
                        tel = socio.get("telefono", "")
                        if tel:
                            destinatarios.append({
                                "nombre": socio.get("nombre", "Socio"),
                                "telefono": tel,
                                "variables": {
                                    "nombre": socio.get("nombre", "Socio"),
                                    "fecha_fin": fecha_fin,
                                },
                            })

        elif "inactivos" in tipo_envio.lower():
            rs_s = api_get("/api/socios", params={"size": 200, "activo": True})
            if rs_s and rs_s.status_code == 200:
                resp = rs_s.json()
                lista = resp.get("items", []) if isinstance(resp, dict) else resp
                corte = str(date.today() - timedelta(days=15))
                for socio in lista:
                    r_asi = api_get("/api/asistencias", params={
                        "socio_id": socio["id"], "limit": 1
                    })
                    if r_asi and r_asi.status_code == 200:
                        asistencias = r_asi.json()
                        sin_asistir = True
                        if asistencias:
                            from datetime import datetime as _dt
                            ultima = asistencias[0].get("fecha_hora", "")
                            try:
                                ultima_date = _dt.fromisoformat(ultima[:10]).date()
                                if str(ultima_date) >= corte:
                                    sin_asistir = False
                            except Exception:
                                pass
                        if sin_asistir and socio.get("telefono"):
                            destinatarios.append({
                                "nombre": socio["nombre"],
                                "telefono": socio["telefono"],
                                "variables": {
                                    "nombre": socio["nombre"],
                                    "dias_sin_asistir": "15+",
                                },
                            })

        else:
            rs_s = api_get("/api/socios", params={"size": 200, "activo": True})
            if rs_s and rs_s.status_code == 200:
                resp = rs_s.json()
                lista = resp.get("items", []) if isinstance(resp, dict) else resp
                for socio in lista:
                    if socio.get("telefono"):
                        destinatarios.append({
                            "nombre": socio["nombre"],
                            "telefono": socio["telefono"],
                            "variables": {"nombre": socio["nombre"]},
                        })

        # Mostrar tabla de destinatarios
        st.markdown(f"##### Destinatarios ({len(destinatarios)})")
        if destinatarios:
            import pandas as pd
            df_dest = pd.DataFrame([
                {"Nombre": d["nombre"], "Teléfono": d["telefono"]}
                for d in destinatarios
            ])
            st.dataframe(df_dest, use_container_width=True, hide_index=True)
        else:
            st.info("No se encontraron destinatarios con número de teléfono para el filtro seleccionado.")

        if st.button("🚀 Enviar a todos", type="primary", use_container_width=True, disabled=not destinatarios):
            import time
            sid_env = st.session_state.get("twilio_sid") or os.getenv("TWILIO_ACCOUNT_SID", "")
            token_env = st.session_state.get("twilio_token") or os.getenv("TWILIO_AUTH_TOKEN", "")
            from_num_env = (
                st.session_state.get("twilio_from")
                or os.getenv("TWILIO_WHATSAPP_FROM", "whatsapp:+14155238886")
            )

            if not sid_env or not token_env:
                st.error("⚠️ Configurá Twilio primero en la pestaña 'Configuración Twilio'.")
            else:
                try:
                    from twilio.rest import Client
                    client = Client(sid_env, token_env)
                except ImportError:
                    st.error("El paquete `twilio` no está instalado. Ejecutá: `pip install twilio`")
                    st.stop()

                plantilla_body = PLANTILLAS[plantilla_masiva]["mensaje"]
                enviados, errores = 0, 0
                progress = st.progress(0, text="Iniciando envío...")
                log = st.empty()

                for i, dest in enumerate(destinatarios):
                    try:
                        variables = {
                            "nombre": dest["nombre"],
                            "plan": "tu plan actual",
                            "monto": "0",
                            "fecha_vencimiento": str(date.today()),
                            "fecha_fin": str(date.today() + timedelta(days=7)),
                            "dias_sin_asistir": "15+",
                        }
                        variables.update(dest.get("variables", {}))
                        try:
                            cuerpo = plantilla_body.format(**variables)
                        except (KeyError, IndexError):
                            cuerpo = plantilla_body

                        client.messages.create(
                            body=cuerpo,
                            from_=from_num_env,
                            to=_wa_number(dest["telefono"]),
                        )
                        enviados += 1
                    except Exception as e:
                        errores += 1
                        log.warning(f"⚠️ Error con {dest['nombre']}: {e}")

                    pct = (i + 1) / len(destinatarios)
                    progress.progress(pct, text=f"Enviando {i + 1}/{len(destinatarios)}...")
                    time.sleep(1)  # Respetar rate limit de Twilio

                progress.empty()
                if errores == 0:
                    st.success(f"✅ Envío completado: {enviados} mensajes enviados correctamente.")
                else:
                    st.warning(f"Envío finalizado: {enviados} exitosos, {errores} con error.")

    # ═══════════════════════════════════════════
    # CONFIGURACIÓN TWILIO
    # ═══════════════════════════════════════════
    with tab_config:
        st.markdown("##### Configuración de Twilio para WhatsApp")
        st.caption(
            "Para enviar mensajes por WhatsApp necesitás una cuenta de Twilio. "
            "Podés crear una cuenta gratuita en [twilio.com](https://www.twilio.com/try-twilio) "
            "y activar el sandbox de WhatsApp."
        )

        st.markdown("")

        # Leer valores actuales: ya cargados en session_state por _load_twilio_config()
        current_sid = st.session_state.get("twilio_sid") or os.getenv("TWILIO_ACCOUNT_SID", "")
        current_token = st.session_state.get("twilio_token") or ""
        current_from = (
            st.session_state.get("twilio_from")
            or os.getenv("TWILIO_WHATSAPP_FROM", "whatsapp:+14155238886")
        )

        if current_sid:
            st.success("✅ Twilio configurado y listo para enviar mensajes.")

        with st.form("twilio_config"):
            sid = st.text_input(
                "Account SID",
                value=current_sid,
                placeholder="ACxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx",
            )
            token = st.text_input(
                "Auth Token",
                type="password",
                value=current_token,
                placeholder="xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx",
            )
            from_num = st.text_input(
                "Número WhatsApp (From)",
                value=current_from,
                help="Formato: whatsapp:+14155238886 (sandbox) o tu número verificado",
            )

            if st.form_submit_button("💾 Guardar configuración", type="primary", use_container_width=True):
                if sid.strip() and token.strip():
                    st.session_state["twilio_sid"] = sid.strip()
                    st.session_state["twilio_token"] = token.strip()
                    st.session_state["twilio_from"] = from_num.strip()
                    saved = _save_twilio_config(sid.strip(), token.strip(), from_num.strip())
                    if saved:
                        st.success("✅ Credenciales guardadas. Se cargarán automáticamente en cada reinicio.")
                    else:
                        st.success("✅ Credenciales cargadas en la sesión actual.")
                else:
                    st.error("Account SID y Auth Token son obligatorios.")

        # ── Diagnóstico de número ──
        st.divider()
        st.markdown("##### 🔍 Verificar formato de número")
        tel_test = st.text_input(
            "Probá un número",
            placeholder="351-123-4567 o 03511234567 o +5493511234567",
            key="tel_diag",
        )
        if tel_test.strip():
            norm = _normalizar_tel_arg(tel_test.strip())
            wa = _wa_number(tel_test.strip())
            st.info(
                f"**Normalizado:** `{norm}` ({len(norm)} dígitos)  \n"
                f"**Se enviará como:** `{wa}`  \n"
                f"{'✅ Formato correcto (10 dígitos)' if len(norm) == 10 else '⚠️ Se esperan 10 dígitos — revisá el número'}"
            )

        st.divider()
        st.markdown("##### ⚠️ Requisito del Sandbox de Twilio")
        st.error(
            "**Si usás el Sandbox de Twilio** (número +1 415 523 8886), el destinatario "
            "**debe haber enviado previamente** el mensaje de activación desde su WhatsApp:\n\n"
            "```\njoin <palabra-del-sandbox>\n```\n\n"
            "al número **+1 415 523 8886**. Sin ese paso, Twilio acepta el envío "
            "(te da un SID) pero WhatsApp nunca entrega el mensaje.  \n\n"
            "Verificá el estado real del mensaje en la "
            "[consola de Twilio → Messaging → Logs](https://console.twilio.com/us1/monitor/logs/sms)."
        )

        st.divider()
        st.markdown("##### Pasos para configurar WhatsApp con Twilio")
        st.markdown("""
1. Creá una cuenta en [Twilio](https://www.twilio.com/try-twilio)
2. Activá el [Sandbox de WhatsApp](https://console.twilio.com/us1/develop/sms/try-it-out/whatsapp-learn)
3. Enviá el código de activación **desde cada teléfono destinatario** al número del sandbox
4. Copiá el Account SID y Auth Token de la [consola de Twilio](https://console.twilio.com/)
5. Pegá las credenciales arriba o en tu archivo `.env`
6. Para producción, solicitá un número WhatsApp Business verificado
        """)
