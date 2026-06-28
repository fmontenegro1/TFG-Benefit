"""Configuración — Parámetros del gimnasio y del scoring de deserción."""
import streamlit as st

# Claves técnicas (usadas en la API y el ETL) → etiqueta legible para la UI
_LABELS = {
    "capacidad_maxima":          "Capacidad máxima",
    "hora_apertura":             "Hora de apertura",
    "hora_cierre":               "Hora de cierre",
    "umbral_hora_ociosa":        "Umbral hora ociosa",
    "ventana_dias":              "Ventana de días",
    "score_base":                "Score base",
    "peso_dias_sin_asistir_21":  "Peso: sin asistir > 21 días",
    "peso_dias_sin_asistir_14":  "Peso: sin asistir > 14 días",
    "peso_dias_sin_asistir_7":   "Peso: sin asistir > 7 días",
    "bonus_asistencia_reciente": "Bonus asistencia reciente",
    "peso_vencimiento_hoy":      "Peso: membresía vencida hoy",
    "peso_deuda":                "Peso: deuda pendiente",
    "umbral_riesgo_alto":        "Umbral riesgo alto",
    "umbral_riesgo_medio":       "Umbral riesgo medio",
}

_DEFAULTS = {
    "gimnasio": [
        {"clave": "capacidad_maxima",   "valor": "80",   "descripcion": "Aforo máximo del gimnasio (personas simultáneas)"},
        {"clave": "hora_apertura",      "valor": "6",    "descripcion": "Hora de apertura del gimnasio (formato 24h)"},
        {"clave": "hora_cierre",        "valor": "23",   "descripcion": "Hora de cierre del gimnasio (formato 24h)"},
        {"clave": "umbral_hora_ociosa", "valor": "0.30", "descripcion": "Ocupación mínima para considerar una franja horaria como activa (0.0 a 1.0)"},
        {"clave": "ventana_dias",       "valor": "30",   "descripcion": "Días analizados para métricas de asistencia y KPIs"},
    ],
    "scoring": [
        {"clave": "score_base",                "valor": "50", "descripcion": "Puntaje de riesgo inicial antes de aplicar los factores"},
        {"clave": "peso_dias_sin_asistir_21",  "valor": "28", "descripcion": "Puntos que se suman al score cuando el socio no asiste hace más de 21 días"},
        {"clave": "peso_dias_sin_asistir_14",  "valor": "20", "descripcion": "Puntos que se suman al score cuando el socio no asiste hace más de 14 días"},
        {"clave": "peso_dias_sin_asistir_7",   "valor": "10", "descripcion": "Puntos que se suman al score cuando el socio no asiste hace más de 7 días"},
        {"clave": "bonus_asistencia_reciente", "valor": "12", "descripcion": "Puntos que se restan del score cuando el socio asistió en los últimos 2 días"},
        {"clave": "peso_vencimiento_hoy",      "valor": "15", "descripcion": "Puntos que se suman al score cuando la membresía ya está vencida"},
        {"clave": "peso_deuda",                "valor": "10", "descripcion": "Puntos que se suman al score cuando el socio tiene deuda pendiente"},
        {"clave": "umbral_riesgo_alto",        "valor": "70", "descripcion": "Score mínimo para clasificar al socio como riesgo alto de deserción"},
        {"clave": "umbral_riesgo_medio",       "valor": "40", "descripcion": "Score mínimo para clasificar al socio como riesgo medio de deserción"},
    ],
}


def _render_tab(cat_label, cat_key, items, api_patch, button_key, success_msg):
    st.markdown(f"##### {cat_label}")
    if not items:
        st.info("No hay parámetros para mostrar.")
        return

    valores = {}
    for cfg in items:
        clave = cfg["clave"]
        label = _LABELS.get(clave, clave)   # nombre legible; fallback a la clave técnica
        try:
            val_num = float(cfg["valor"])
        except (ValueError, TypeError):
            val_num = 0.0

        if "umbral" in clave and "riesgo" not in clave:
            nuevo = st.number_input(
                label,
                value=val_num,
                min_value=0.0,
                max_value=1.0,
                step=0.05,
                format="%.2f",
                key=f"{cat_key}_{clave}",
            )
        else:
            nuevo = st.number_input(
                label,
                value=int(val_num),
                min_value=0,
                step=1,
                key=f"{cat_key}_{clave}",
            )
        if cfg.get("descripcion"):
            st.caption(cfg["descripcion"])
        st.markdown("")
        valores[clave] = {"valor": str(nuevo), "descripcion": cfg.get("descripcion"), "categoria": cat_key}

    if st.button(f"💾 Guardar {cat_label.split(' ', 1)[-1].strip()}", type="primary",
                 use_container_width=True, key=button_key):
        errores = []
        for clave, payload in valores.items():
            r = api_patch(f"/api/configuracion/{clave}", json=payload)
            if not r or r.status_code not in (200, 201):
                errores.append(_LABELS.get(clave, clave))
        if errores:
            st.error(f"Error al guardar: {', '.join(errores)}")
        else:
            st.success(success_msg)


def show(api_get, api_patch):
    user = st.session_state.get("user", {})
    if user.get("rol") != "admin":
        st.warning("Solo los administradores pueden acceder a esta sección.")
        return

    r = api_get("/api/configuracion")
    by_cat = {"gimnasio": [], "scoring": []}

    if r and r.status_code == 200:
        for c in r.json():
            cat = c.get("categoria", "gimnasio")
            if cat in by_cat:
                by_cat[cat].append(c)

    # Usar defaults cuando la BD no tiene registros aún
    for cat in ("gimnasio", "scoring"):
        if not by_cat[cat]:
            by_cat[cat] = [dict(d) for d in _DEFAULTS[cat]]

    tab_gym, tab_scoring = st.tabs(["🏢 Gimnasio", "🎯 Scoring de riesgo"])

    with tab_gym:
        _render_tab(
            "🏢 Parámetros operativos del gimnasio",
            "gimnasio",
            by_cat["gimnasio"],
            api_patch,
            "save_gym",
            "✅ Parámetros de gimnasio guardados correctamente.",
        )

    with tab_scoring:
        st.caption("Estos valores se aplican en la próxima ejecución del pipeline ETL.")
        _render_tab(
            "🎯 Pesos y umbrales del modelo de riesgo",
            "scoring",
            by_cat["scoring"],
            api_patch,
            "save_scoring",
            "✅ Parámetros de scoring guardados. Ejecutá el ETL para aplicarlos.",
        )
