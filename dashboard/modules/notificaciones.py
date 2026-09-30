"""Notificaciones WhatsApp — Envío de mensajes vía Twilio API con historial.

Circuito: el ETL calcula el scoring y deja las alertas en DuckDB (Semáforo);
desde acá se eligen los destinatarios (por ejemplo, socios en riesgo alto), se
arma el mensaje con los datos reales de cada socio, se envía por Twilio y cada
resultado (enviado, entregado o fallido) queda registrado en el historial
(tabla notificaciones, vía /api/notificaciones).
"""
import streamlit as st
import re
import json
import os
from pathlib import Path
from datetime import date, datetime, timedelta

import pandas as pd

from modules.duckdb_helper import query as _q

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


# Plantillas predefinidas de mensajes. Las variables {…} se completan con los
# datos reales de cada socio (ver _variables_socio).
PLANTILLAS = {
    "seguimiento_riesgo": {
        "nombre": "🎯 Seguimiento (riesgo de deserción)",
        "mensaje": (
            "¡Hola {nombre}! Queremos saber cómo venís con tu entrenamiento en "
            "*BENEFIT*. Si necesitás cambiar horarios o tu plan, respondé este "
            "mensaje y te ayudamos. 💪"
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
    "pago_vencido": {
        "nombre": "💳 Pago pendiente",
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
            "Hola {nombre}, tu membresía *{plan}* vence el *{fecha_fin}*. "
            "Renová a tiempo para no perder tu lugar. — BENEFIT 💪"
        ),
    },
    "bienvenida": {
        "nombre": "🎉 Bienvenida",
        "mensaje": (
            "¡Hola {nombre}! 👋 Bienvenido/a a *BENEFIT Centro de Entrenamiento*. "
            "Tu plan *{plan}* está activo. ¡Nos vemos en el gym! 💪"
        ),
    },
    "personalizado": {
        "nombre": "✏️ Mensaje personalizado",
        "mensaje": "",
    },
}

# Tipos de envío masivo → plantilla sugerida
TIPOS_MASIVOS = {
    "riesgo_alto": ("🔴 Socios en riesgo alto (Semáforo)", "seguimiento_riesgo"),
    "pago_vencido": ("💳 Pagos pendientes o vencidos", "pago_vencido"),
    "membresia_por_vencer": ("⏰ Membresías que vencen en los próximos 7 días", "membresia_por_vencer"),
    "inactividad": ("👋 Socios sin asistir hace más de 14 días", "inactividad"),
    "todos": ("📢 Todos los socios activos", "bienvenida"),
}


class _SinDato(dict):
    """Diccionario para str.format_map: una variable faltante se muestra como "—"."""
    def __missing__(self, key):
        return "—"


def _fecha_ar(iso: str) -> str:
    """'2026-09-27' -> '27/09/2026'."""
    try:
        return date.fromisoformat(str(iso)[:10]).strftime("%d/%m/%Y")
    except ValueError:
        return str(iso)


def _armar_mensaje(plantilla_key: str, variables: dict) -> str:
    return PLANTILLAS[plantilla_key]["mensaje"].format_map(_SinDato(variables))


def _lista(resp):
    if not resp or resp.status_code != 200:
        return []
    data = resp.json()
    return data.get("items", []) if isinstance(data, dict) else data


def _socios_activos(api_get) -> list[dict]:
    return _lista(api_get("/api/socios", params={"size": 500, "activo": True}))


def _metricas_semaforo() -> pd.DataFrame:
    """Última corrida del scoring (ETL → DuckDB)."""
    return _q(
        "SELECT socio_id, dias_sin_asistir, risk_score, risk_level, recomendacion "
        "FROM fact_socio_metricas "
        "WHERE fecha_calculo = (SELECT MAX(fecha_calculo) FROM fact_socio_metricas)"
    )


def _variables_socio(api_get, socio: dict, metricas: pd.DataFrame) -> dict:
    """Datos reales del socio para completar las plantillas."""
    variables = {"nombre": socio["nombre"].split(" ")[0]}

    membresias = _lista(api_get("/api/membresias", params={"socio_id": socio["id"], "estado": "activa"}))
    if membresias:
        m = membresias[0]
        variables["plan"] = (m.get("plan") or {}).get("nombre", "tu plan")
        variables["fecha_fin"] = _fecha_ar(m.get("fecha_fin", ""))

    pagos = _lista(api_get("/api/pagos", params={"socio_id": socio["id"]}))
    deuda = [p for p in pagos if p.get("estado") in ("pendiente", "vencido")]
    if deuda:
        p = sorted(deuda, key=lambda x: x.get("fecha_vencimiento", ""))[0]
        variables["monto"] = f"{float(p['monto']):,.0f}".replace(",", ".")
        variables["fecha_vencimiento"] = _fecha_ar(p.get("fecha_vencimiento", ""))

    fila = metricas[metricas["socio_id"] == str(socio["id"])] if not metricas.empty else pd.DataFrame()
    if not fila.empty:
        variables["dias_sin_asistir"] = int(fila.iloc[0]["dias_sin_asistir"])
    else:
        asist = _lista(api_get("/api/asistencias", params={"socio_id": socio["id"], "limit": 1}))
        if asist:
            ultima = datetime.fromisoformat(asist[0]["fecha_hora"][:10]).date()
            variables["dias_sin_asistir"] = (date.today() - ultima).days
    return variables


def _credenciales_twilio():
    sid = st.session_state.get("twilio_sid") or os.getenv("TWILIO_ACCOUNT_SID", "")
    token = st.session_state.get("twilio_token") or os.getenv("TWILIO_AUTH_TOKEN", "")
    from_num = st.session_state.get("twilio_from") or os.getenv("TWILIO_WHATSAPP_FROM", "whatsapp:+14155238886")
    return sid, token, from_num


def _cliente_twilio():
    """Devuelve (client, from_num) o (None, None) si Twilio no está configurado."""
    sid, token, from_num = _credenciales_twilio()
    if not sid or not token:
        st.error(
            "⚠️ Twilio no está configurado. El administrador debe cargar las credenciales "
            "en la pestaña **Configuración Twilio** o en el archivo `.env`."
        )
        return None, None
    try:
        from twilio.rest import Client
    except ImportError:
        st.error("El paquete `twilio` no está instalado. Ejecutá: `pip install twilio`")
        return None, None
    return Client(sid, token), from_num


def _enviar_y_registrar(api_post, client, from_num, socio, plantilla, motivo, mensaje, verificar=False):
    """Envía el mensaje por Twilio y registra el resultado en el historial.

    Devuelve (estado, detalle) con estado en: enviado | entregado | fallido.
    """
    telefono = socio.get("telefono", "")
    estado, sid_msg, error = "fallido", None, None
    try:
        msg = client.messages.create(body=mensaje, from_=from_num, to=_wa_number(telefono))
        sid_msg, estado = msg.sid, "enviado"
        if verificar:
            import time
            time.sleep(3)  # se consulta el estado real del mensaje unos segundos después
            real = client.messages(msg.sid).fetch()
            if real.status in ("delivered", "read"):
                estado = "entregado"
            elif real.status in ("failed", "undelivered"):
                estado, error = "fallido", f"Twilio {real.status} (código {real.error_code})"
    except Exception as e:  # error de red, credenciales o número inválido
        error = str(e)[:500]

    r = api_post("/api/notificaciones", json={
        "socio_id": socio.get("id"),
        "telefono": telefono,
        "plantilla": plantilla,
        "motivo": motivo,
        "mensaje": mensaje,
        "estado": estado,
        "twilio_sid": sid_msg,
        "error": error,
    })
    if not r or r.status_code != 201:
        st.warning("El mensaje se procesó pero no se pudo guardar en el historial.")
    return estado, error or sid_msg


def show(api_get, api_post):
    _load_twilio_config()
    es_admin = (st.session_state.get("user") or {}).get("rol") == "admin"

    nombres_tabs = ["📲 Enviar mensaje", "📢 Envío masivo", "🗂️ Historial"]
    if es_admin:
        nombres_tabs.append("⚙️ Configuración Twilio")
    tabs = st.tabs(nombres_tabs)

    socios = _socios_activos(api_get)
    metricas = _metricas_semaforo()

    with tabs[0]:
        _tab_individual(api_get, api_post, socios, metricas)
    with tabs[1]:
        _tab_masivo(api_get, api_post, socios, metricas)
    with tabs[2]:
        _tab_historial(api_get, socios)
    if es_admin:
        with tabs[3]:
            _tab_configuracion()


def _tab_individual(api_get, api_post, socios, metricas):
    st.markdown("##### Enviar notificación WhatsApp")
    if not socios:
        st.warning("No hay socios activos registrados.")
        return

    riesgo = {}
    if not metricas.empty:
        riesgo = dict(zip(metricas["socio_id"], metricas["risk_level"]))
    emoji = {"alto": "🔴", "medio": "🟡", "bajo": "🟢"}

    c1, c2 = st.columns([2, 1])
    with c1:
        socio = st.selectbox(
            "Seleccionar socio",
            socios,
            format_func=lambda s: (
                f"{emoji.get(riesgo.get(str(s['id'])), '⚪')} {s['nombre']} — "
                f"Tel: {s.get('telefono') or 'sin teléfono'}"
            ),
        )
    with c2:
        plantilla_key = st.selectbox(
            "Plantilla", list(PLANTILLAS.keys()), format_func=lambda k: PLANTILLAS[k]["nombre"]
        )

    telefono = socio.get("telefono") or ""
    if plantilla_key == "personalizado":
        mensaje = st.text_area("Mensaje", placeholder="Escribí tu mensaje personalizado...", height=120)
    else:
        variables = _variables_socio(api_get, socio, metricas)
        mensaje = st.text_area(
            "Mensaje (podés editarlo)", value=_armar_mensaje(plantilla_key, variables), height=120,
            key=f"msg_{socio['id']}_{plantilla_key}",
        )

    if not telefono:
        st.caption("⚠️ Este socio no tiene teléfono. Editalo en la sección Socios.")

    if st.button("📲 Enviar WhatsApp", type="primary", disabled=not telefono):
        if not mensaje.strip():
            st.warning("El mensaje no puede estar vacío.")
            return
        client, from_num = _cliente_twilio()
        if not client:
            return
        with st.spinner(f"Enviando a {_wa_number(telefono)}..."):
            estado, detalle = _enviar_y_registrar(
                api_post, client, from_num, socio, plantilla_key, "individual", mensaje, verificar=True
            )
        if estado == "entregado":
            st.success(f"✅ Mensaje entregado a {socio['nombre']}.")
        elif estado == "enviado":
            st.info(
                f"📤 Mensaje enviado (SID `{detalle}`). Si no llega, verificá que el destinatario "
                "esté registrado en el Sandbox de Twilio."
            )
        else:
            st.error(f"❌ No se pudo enviar: {detalle}")


def _destinatarios(api_get, tipo, socios, metricas) -> list[dict]:
    """Socios activos con teléfono que cumplen el criterio del envío masivo."""
    con_tel = [s for s in socios if s.get("telefono")]
    if tipo == "todos":
        return con_tel

    if tipo in ("riesgo_alto", "inactividad"):
        if metricas.empty:
            st.warning("Este filtro usa el scoring del Semáforo: ejecutá primero el pipeline ETL.")
            return []
        if tipo == "riesgo_alto":
            ids = set(metricas.loc[metricas["risk_level"] == "alto", "socio_id"])
        else:
            ids = set(metricas.loc[metricas["dias_sin_asistir"] > 14, "socio_id"])
        return [s for s in con_tel if str(s["id"]) in ids]

    if tipo == "pago_vencido":
        pagos = _lista(api_get("/api/pagos", params={"estado": "vencido"})) + \
            _lista(api_get("/api/pagos", params={"estado": "pendiente"}))
        ids = {p["socio_id"] for p in pagos}
        return [s for s in con_tel if s["id"] in ids]

    if tipo == "membresia_por_vencer":
        limite = str(date.today() + timedelta(days=7))
        membs = _lista(api_get("/api/membresias", params={"estado": "activa"}))
        ids = {m["socio_id"] for m in membs if m.get("fecha_fin", "") <= limite}
        return [s for s in con_tel if s["id"] in ids]

    return []


def _tab_masivo(api_get, api_post, socios, metricas):
    st.markdown("##### Envío masivo de notificaciones")
    st.caption("Cada mensaje se arma con los datos reales del socio y queda registrado en el historial.")

    tipo = st.selectbox(
        "Destinatarios", list(TIPOS_MASIVOS.keys()), format_func=lambda k: TIPOS_MASIVOS[k][0]
    )
    plantillas_masivas = [k for k in PLANTILLAS if k != "personalizado"]
    plantilla_key = st.selectbox(
        "Plantilla",
        plantillas_masivas,
        index=plantillas_masivas.index(TIPOS_MASIVOS[tipo][1]),
        format_func=lambda k: PLANTILLAS[k]["nombre"],
    )

    destinatarios = _destinatarios(api_get, tipo, socios, metricas)
    st.markdown(f"##### Destinatarios ({len(destinatarios)})")
    if not destinatarios:
        st.info("No hay socios con teléfono que cumplan el criterio seleccionado.")
        return

    tabla = pd.DataFrame([{"Nombre": d["nombre"], "Teléfono": d["telefono"]} for d in destinatarios])
    if not metricas.empty:
        m = metricas.set_index("socio_id")
        tabla["Riesgo"] = [m["risk_level"].get(str(d["id"]), "—") for d in destinatarios]
        tabla["Acción sugerida"] = [m["recomendacion"].get(str(d["id"]), "—") for d in destinatarios]
    st.dataframe(tabla, use_container_width=True, hide_index=True)

    ejemplo = _armar_mensaje(plantilla_key, _variables_socio(api_get, destinatarios[0], metricas))
    st.caption("Vista previa (primer destinatario):")
    st.info(ejemplo)

    if st.button("🚀 Enviar a todos", type="primary", use_container_width=True):
        client, from_num = _cliente_twilio()
        if not client:
            return
        import time
        resultados = {"enviado": 0, "entregado": 0, "fallido": 0}
        progress = st.progress(0, text="Iniciando envío...")
        for i, socio in enumerate(destinatarios):
            mensaje = _armar_mensaje(plantilla_key, _variables_socio(api_get, socio, metricas))
            estado, detalle = _enviar_y_registrar(api_post, client, from_num, socio, plantilla_key, tipo, mensaje)
            resultados[estado] += 1
            if estado == "fallido":
                st.warning(f"⚠️ {socio['nombre']}: {detalle}")
            progress.progress((i + 1) / len(destinatarios), text=f"Enviando {i + 1}/{len(destinatarios)}...")
            time.sleep(1)  # respetar el límite de mensajes por segundo de Twilio
        progress.empty()
        ok = resultados["enviado"] + resultados["entregado"]
        if resultados["fallido"] == 0:
            st.success(f"✅ Envío completado: {ok} mensajes enviados.")
        else:
            st.warning(f"Envío finalizado: {ok} enviados, {resultados['fallido']} con error.")


def _tab_historial(api_get, socios):
    st.markdown("##### Historial de notificaciones")
    items = _lista(api_get("/api/notificaciones", params={"limit": 500}))
    if not items:
        st.info("Todavía no se enviaron notificaciones.")
        return
    nombres = {s["id"]: s["nombre"] for s in socios}
    df = pd.DataFrame(items)
    df["Fecha"] = pd.to_datetime(df["created_at"]).dt.strftime("%d/%m/%Y %H:%M")
    df["Socio"] = df["socio_id"].map(nombres).fillna("—")
    df["Plantilla"] = df["plantilla"].map(lambda k: PLANTILLAS.get(k, {}).get("nombre", k))

    c1, c2, c3 = st.columns(3)
    c1.metric("Total", len(df))
    c2.metric("Enviados / entregados", int(df["estado"].isin(["enviado", "entregado"]).sum()))
    c3.metric("Fallidos", int((df["estado"] == "fallido").sum()))

    filtro = st.selectbox("Estado", ["Todos", "enviado", "entregado", "fallido"], key="hist_estado")
    if filtro != "Todos":
        df = df[df["estado"] == filtro]
    st.dataframe(
        df[["Fecha", "Socio", "telefono", "Plantilla", "motivo", "estado", "mensaje", "error"]].rename(
            columns={"telefono": "Teléfono", "motivo": "Motivo", "estado": "Estado",
                     "mensaje": "Mensaje", "error": "Error"}
        ),
        use_container_width=True,
        hide_index=True,
    )


def _tab_configuracion():
    """Credenciales de Twilio (solo administrador)."""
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
