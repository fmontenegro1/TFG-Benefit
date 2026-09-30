"""
BENEFIT Centro de Entrenamiento
Sistema integral de gestión y analítica predictiva
──────────────────────────────────────────────────
Rediseño completo: tema oscuro, sidebar con iconos,
cards profesionales, identidad visual Benefit.
"""
import html
import os
from pathlib import Path

import httpx
import streamlit as st
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")
API_URL = os.getenv("API_URL", "http://localhost:8000")

st.set_page_config(
    page_title="Benefit · Sistema de gestión",
    page_icon="💪",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ═══════════════════════════════════════════════════════════
# CSS GLOBAL – Tema oscuro + identidad Benefit
# ═══════════════════════════════════════════════════════════
BENEFIT_CSS = """
<style>
/* ── Google Fonts ── */
@import url('https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;500;600;700;800&family=JetBrains+Mono:wght@400;500&display=swap');

/* ── Variables globales ── */
:root {
    --benefit-blue: #1E90FF;
    --benefit-blue-dark: #0066CC;
    --benefit-blue-glow: rgba(30,144,255,0.15);
    --benefit-bg: #0a0a0a;
    --benefit-surface: #111113;
    --benefit-surface2: #1a1a1e;
    --benefit-border: #2a2a2e;
    --benefit-text: #e8e8ec;
    --benefit-text-muted: #888892;
    --benefit-green: #22c55e;
    --benefit-red: #ef4444;
    --benefit-amber: #f59e0b;
    --benefit-purple: #a855f7;
}

/* ── Base ── */
.stApp, [data-testid="stAppViewContainer"] {
    font-family: 'Outfit', sans-serif !important;
}
.stApp { background: var(--benefit-bg) !important; }

/* ── Sidebar ── */
[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #0d0d10 0%, #111116 50%, #0d0d10 100%) !important;
    border-right: 1px solid var(--benefit-border) !important;
}
[data-testid="stSidebar"] * {
    font-family: 'Outfit', sans-serif !important;
}
[data-testid="stSidebar"] .stRadio [role="radiogroup"] > label {
    color: var(--benefit-text-muted) !important;
    font-size: 14px !important;
    font-weight: 500 !important;
    padding: 10px 16px !important;
    border-radius: 10px !important;
    margin: 2px 0 !important;
    transition: all 0.2s ease !important;
    cursor: pointer !important;
    display: block !important;
}
[data-testid="stSidebar"] .stRadio [role="radiogroup"] > label:hover {
    background: var(--benefit-blue-glow) !important;
    color: var(--benefit-blue) !important;
}

/* Ocultar radio circles nativos */
[data-testid="stSidebar"] .stRadio [role="radiogroup"] > label > div:first-child {
    display: none !important;
}

/* ── Botones ── */
.stButton > button[kind="primary"],
.stButton > button[data-testid="stBaseButton-primary"] {
    background: linear-gradient(135deg, var(--benefit-blue-dark), var(--benefit-blue)) !important;
    border: none !important;
    color: white !important;
    font-weight: 600 !important;
    font-family: 'Outfit', sans-serif !important;
    border-radius: 10px !important;
    padding: 0.5rem 1.5rem !important;
    letter-spacing: 0.3px !important;
    transition: all 0.25s ease !important;
    box-shadow: 0 2px 12px rgba(30,144,255,0.2) !important;
}
.stButton > button[kind="primary"]:hover {
    box-shadow: 0 4px 20px rgba(30,144,255,0.4) !important;
    transform: translateY(-1px) !important;
}
.stButton > button:not([kind="primary"]) {
    border: 1px solid var(--benefit-border) !important;
    background: var(--benefit-surface) !important;
    color: var(--benefit-text) !important;
    border-radius: 10px !important;
    font-family: 'Outfit', sans-serif !important;
}
.stFormSubmitButton > button {
    background: linear-gradient(135deg, #0066CC, #1E90FF) !important;
    border: none !important;
    color: white !important;
    font-weight: 600 !important;
    border-radius: 10px !important;
}


/* ── Métricas ── */
div[data-testid="stMetric"] {
    background: var(--benefit-surface) !important;
    border: 1px solid var(--benefit-border) !important;
    border-radius: 14px !important;
    padding: 18px 20px !important;
    transition: all 0.2s ease !important;
}
div[data-testid="stMetric"]:hover {
    border-color: var(--benefit-blue) !important;
    box-shadow: 0 0 20px var(--benefit-blue-glow) !important;
}
div[data-testid="stMetric"] label {
    color: var(--benefit-text-muted) !important;
    font-size: 12px !important;
    font-weight: 500 !important;
    text-transform: uppercase !important;
    letter-spacing: 0.8px !important;
}
div[data-testid="stMetric"] [data-testid="stMetricValue"] {
    color: var(--benefit-text) !important;
    font-weight: 700 !important;
    font-size: 26px !important;
}

/* ── Tabs ── */
.stTabs [data-baseweb="tab-list"] {
    background: var(--benefit-surface) !important;
    border-radius: 12px !important;
    padding: 4px !important;
    gap: 4px !important;
    border: 1px solid var(--benefit-border) !important;
}
.stTabs [data-baseweb="tab"] {
    border-radius: 8px !important;
    color: var(--benefit-text-muted) !important;
    font-weight: 500 !important;
    font-family: 'Outfit', sans-serif !important;
}
.stTabs [aria-selected="true"] {
    background: linear-gradient(135deg, var(--benefit-blue-dark), var(--benefit-blue)) !important;
    color: white !important;
}
.stTabs [data-baseweb="tab-highlight"],
.stTabs [data-baseweb="tab-border"] {
    display: none !important;
}

/* ── Inputs ── */
.stTextInput input, .stNumberInput input, .stDateInput input,
.stSelectbox [data-baseweb="select"], .stTextArea textarea {
    background: var(--benefit-surface2) !important;
    border: 1px solid var(--benefit-border) !important;
    border-radius: 10px !important;
    color: var(--benefit-text) !important;
    font-family: 'Outfit', sans-serif !important;
}
.stTextInput input:focus, .stNumberInput input:focus, .stTextArea textarea:focus {
    border-color: var(--benefit-blue) !important;
    box-shadow: 0 0 0 2px var(--benefit-blue-glow) !important;
}

/* ── Header Benefit ── */
.benefit-header {
    background: linear-gradient(135deg, #0d0d12 0%, #12121a 50%, #0a0a12 100%);
    border: 1px solid var(--benefit-border);
    padding: 24px 32px;
    border-radius: 16px;
    margin-bottom: 24px;
    position: relative;
    overflow: hidden;
}
.benefit-header::before {
    content: '';
    position: absolute;
    top: -50%;
    right: -20%;
    width: 400px;
    height: 400px;
    background: radial-gradient(circle, rgba(30,144,255,0.06) 0%, transparent 70%);
    pointer-events: none;
}
.benefit-header h1 {
    color: white !important;
    margin: 0 !important;
    font-family: 'Outfit', sans-serif !important;
    font-weight: 800 !important;
    letter-spacing: 1px;
}
.benefit-header .blue { color: var(--benefit-blue); }
.benefit-header .subtitle {
    color: var(--benefit-text-muted);
    font-size: 14px;
    font-weight: 400;
    margin-top: 4px;
}

/* ── Logo sidebar ── */
.sidebar-logo {
    text-align: center;
    padding: 20px 0 10px 0;
}
.sidebar-logo h2 {
    font-family: 'Outfit', sans-serif !important;
    font-weight: 800 !important;
    font-size: 28px !important;
    letter-spacing: 2px !important;
    margin: 0 !important;
    color: white !important;
}
.sidebar-logo .blue { color: var(--benefit-blue) !important; }
.sidebar-logo .tagline {
    font-size: 9px;
    letter-spacing: 3px;
    color: var(--benefit-text-muted);
    margin: 2px 0 0 0;
    font-weight: 500;
}
.sidebar-user {
    background: #1a1a1e;
    border: 1px solid #2a2a2e;
    border-radius: 10px;
    padding: 10px 14px;
    margin: 12px 0;
    display: flex;
    align-items: center;
    gap: 10px;
}
.sidebar-user .avatar {
    width: 36px;
    height: 36px;
    border-radius: 50%;
    background: linear-gradient(135deg, #0066CC, #1E90FF);
    display: flex;
    align-items: center;
    justify-content: center;
    color: white;
    font-weight: 700;
    font-size: 14px;
    flex-shrink: 0;
}
.sidebar-user .info .name {
    color: #e8e8ec;
    font-weight: 600;
    font-size: 13px;
}
.sidebar-user .info .role {
    color: #888892;
    font-size: 11px;
    text-transform: uppercase;
    letter-spacing: 0.5px;
}

.sidebar-section {
    color: #888892 !important;
    font-size: 10px !important;
    font-weight: 600 !important;
    text-transform: uppercase !important;
    letter-spacing: 1.5px !important;
    padding: 16px 16px 6px 16px !important;
    margin: 0 !important;
}

/* ── Badges ── */
.badge {
    display: inline-block;
    padding: 3px 10px;
    border-radius: 20px;
    font-size: 12px;
    font-weight: 600;
    letter-spacing: 0.3px;
}
.badge-active { background: rgba(34,197,94,0.15); color: #22c55e; border: 1px solid rgba(34,197,94,0.3); }
.badge-inactive { background: rgba(239,68,68,0.15); color: #ef4444; border: 1px solid rgba(239,68,68,0.3); }
.badge-pending { background: rgba(245,158,11,0.15); color: #f59e0b; border: 1px solid rgba(245,158,11,0.3); }
.badge-blue { background: rgba(30,144,255,0.15); color: #1E90FF; border: 1px solid rgba(30,144,255,0.3); }
.badge-purple { background: rgba(168,85,247,0.15); color: #a855f7; border: 1px solid rgba(168,85,247,0.3); }

/* ── Scrollbar ── */
::-webkit-scrollbar { width: 6px; }
::-webkit-scrollbar-track { background: var(--benefit-bg); }
::-webkit-scrollbar-thumb { background: var(--benefit-border); border-radius: 3px; }
::-webkit-scrollbar-thumb:hover { background: var(--benefit-blue); }

/* Ocultar chrome de Streamlit */
#MainMenu { visibility: hidden; }
footer { visibility: hidden; }
header[data-testid="stHeader"] { background: transparent !important; }

.stDataFrame { border-radius: 12px; overflow: hidden; }
</style>
"""
st.markdown(BENEFIT_CSS, unsafe_allow_html=True)

# ═══════════════════════════════════════════════════════════
# SESSION STATE
# ═══════════════════════════════════════════════════════════
if "token" not in st.session_state:
    st.session_state.token = None
if "user" not in st.session_state:
    st.session_state.user = None

# ═══════════════════════════════════════════════════════════
# API HELPERS
# ═══════════════════════════════════════════════════════════
def api_h():
    return {"Authorization": f"Bearer {st.session_state.token}"} if st.session_state.token else {}


@st.cache_data(ttl=20, show_spinner=False)
def _cached_get(url: str, token: str, params_key: str = "") -> tuple:
    """Cache GET requests 20s para reducir llamadas repetidas al backend."""
    import json
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    params = json.loads(params_key) if params_key else None
    try:
        r = httpx.get(url, headers=headers, params=params, timeout=10)
        return r.status_code, r.text
    except Exception as e:
        return 0, str(e)


class _FakeResponse:
    """Wrapper liviano para mantener la interfaz .status_code / .json() / .text."""
    def __init__(self, status_code: int, text: str):
        self.status_code = status_code
        self.text = text
    def json(self):
        import json
        return json.loads(self.text)


def api_get(path, params=None):
    import json as _json
    token = st.session_state.token or ""
    params_key = _json.dumps(params, sort_keys=True, default=str) if params else ""
    status, text = _cached_get(f"{API_URL}{path}", token, params_key)
    if status == 401:
        st.session_state.token = None
        st.rerun()
    if status == 0:
        st.error(f"⚠️ Error de conexión al servidor")
        return None
    return _FakeResponse(status, text)

def _invalidate_cache():
    """Limpiar caché de GET luego de una mutación para ver datos actualizados."""
    _cached_get.clear()


def api_post(path, json=None, data=None, files=None):
    try:
        r = httpx.post(f"{API_URL}{path}", headers=api_h(), json=json, data=data, files=files, timeout=30)
        if r and r.status_code in (200, 201):
            _invalidate_cache()
        return r
    except Exception as e:
        st.error(f"⚠️ Error: {e}")
        return None

def api_put(path, json=None):
    try:
        r = httpx.put(f"{API_URL}{path}", headers=api_h(), json=json, timeout=10)
        if r and r.status_code == 200:
            _invalidate_cache()
        return r
    except Exception as e:
        st.error(f"⚠️ Error: {e}")
        return None

def api_patch(path, json=None):
    try:
        r = httpx.patch(f"{API_URL}{path}", headers=api_h(), json=json, timeout=10)
        if r and r.status_code == 200:
            _invalidate_cache()
        return r
    except Exception as e:
        st.error(f"⚠️ Error: {e}")
        return None

def api_delete(path):
    try:
        r = httpx.delete(f"{API_URL}{path}", headers=api_h(), timeout=10)
        if r and r.status_code == 200:
            _invalidate_cache()
        return r
    except Exception as e:
        st.error(f"⚠️ Error: {e}")
        return None


# ═══════════════════════════════════════════════════════════
# LOGIN
# ═══════════════════════════════════════════════════════════
def show_login():
    st.markdown("""
    <style>
    /* ── Login responsive ── */
    .login-header {
        text-align: center;
        padding: 48px 0 32px;
    }
    .login-header h1 {
        font-family: 'Outfit', sans-serif;
        font-weight: 800;
        font-size: clamp(36px, 8vw, 56px);
        letter-spacing: 3px;
        margin: 0;
        color: white;
    }
    .login-header .tagline {
        font-size: 11px;
        letter-spacing: 4px;
        color: #888;
        margin-top: 6px;
        font-weight: 500;
    }
    .login-divider {
        width: 60px; height: 3px;
        background: linear-gradient(90deg, #0066CC, #1E90FF);
        margin: 20px auto 0;
        border-radius: 2px;
    }
    /* Ocultar columnas laterales del login en pantallas pequeñas */
    @media (max-width: 640px) {
        [data-testid="stHorizontalBlock"] > [data-testid="column"]:first-child,
        [data-testid="stHorizontalBlock"] > [data-testid="column"]:last-child {
            display: none !important;
        }
        [data-testid="stHorizontalBlock"] > [data-testid="column"]:nth-child(2) {
            width: 100% !important;
            min-width: 100% !important;
            flex: 1 1 100% !important;
        }
    }
    </style>
    <div class="login-header">
        <h1>BENE<span style="color:#1E90FF;">FIT</span></h1>
        <p class="tagline">CENTRO DE ENTRENAMIENTO</p>
        <div class="login-divider"></div>
    </div>
    """, unsafe_allow_html=True)

    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        st.markdown("#### Iniciar sesión")
        with st.form("login_form"):
            email = st.text_input("Email", placeholder="usuario@benefit.com", label_visibility="collapsed")
            password = st.text_input("Contraseña", type="password", placeholder="Contraseña", label_visibility="collapsed")
            submitted = st.form_submit_button("Ingresar", use_container_width=True, type="primary")

        if submitted:
            if not email or not password:
                st.error("Completá ambos campos")
            else:
                r = api_post("/api/auth/login", json={"email": email, "password": password})
                if r and r.status_code == 200:
                    d = r.json()
                    st.session_state.token = d["access_token"]
                    st.session_state.user = d["user"]
                    st.rerun()
                elif r is not None and r.status_code == 422:
                    st.error("El email no tiene un formato válido")
                elif r is not None and r.status_code in (401, 403):
                    # 401: email o contraseña incorrectos · 403: usuario desactivado
                    st.error(r.json().get("detail", "Credenciales incorrectas"))
                else:
                    st.error("No se pudo conectar con el servidor")


# ═══════════════════════════════════════════════════════════
# NAVEGACIÓN POR ROL
# ═══════════════════════════════════════════════════════════
def get_menu_items(rol):
    """Retorna las opciones de menú según el rol del usuario."""
    menu_admin = {
        "gestión": [
            ("📊", "Resumen"),
            ("👥", "Socios"),
            ("💳", "Membresías y pagos"),
            ("✅", "Check-in"),
            ("🏋️", "Clases y reservas"),
            ("🎬", "Ejercicios y rutinas"),
            ("📲", "Notificaciones"),
            ("🔑", "Usuarios"),
            ("⚙️", "Configuración"),
        ],
        "analítica": [
            ("📉", "Retención y churn"),
            ("🏢", "Capacidad y ocupación"),
            ("💰", "Financiero"),
            ("🎯", "Semáforo de socios"),
        ],
    }
    menu_recepcionista = {
        "gestión": [
            ("📊", "Resumen"),
            ("👥", "Socios"),
            ("💳", "Membresías y pagos"),
            ("✅", "Check-in"),
            ("🏋️", "Clases y reservas"),
            ("📲", "Notificaciones"),
        ],
        "analítica": [],
    }
    menu_entrenador = {
        "gestión": [
            ("📊", "Resumen"),
            ("👥", "Socios"),
            ("🏋️", "Clases y reservas"),
            ("🎬", "Ejercicios y rutinas"),
        ],
        "analítica": [],
    }
    menu_socio = {
        "gestión": [
            ("🎬", "Mi rutina"),
        ],
        "analítica": [],
    }
    menus = {
        "admin": menu_admin,
        "recepcionista": menu_recepcionista,
        "entrenador": menu_entrenador,
        "socio": menu_socio,
    }
    return menus.get(rol, menu_socio)


# ═══════════════════════════════════════════════════════════
# MAIN APP
# ═══════════════════════════════════════════════════════════
if not st.session_state.token:
    show_login()
else:
    user = st.session_state.user
    rol = user.get("rol", "socio")
    menu = get_menu_items(rol)
    initials = html.escape("".join([w[0] for w in user["nombre"].split()[:2]]).upper())
    nombre_html = html.escape(user["nombre"])

    # ── Sidebar ──
    with st.sidebar:
        st.markdown(f"""
        <div class="sidebar-logo">
            <h2>BENE<span class="blue">FIT</span></h2>
            <p class="tagline">CENTRO DE ENTRENAMIENTO</p>
        </div>
        <div class="sidebar-user">
            <div class="avatar">{initials}</div>
            <div class="info">
                <div class="name">{nombre_html}</div>
                <div class="role">{rol}</div>
            </div>
        </div>
        """, unsafe_allow_html=True)

        # Construir listas de opciones por sección
        gestion_opts = [f"{icon}  {label}" for icon, label in menu.get("gestión", [])]
        analitica_opts = [f"{icon}  {label}" for icon, label in menu.get("analítica", [])]

        # Inicializar página activa y versiones de reset
        if "active_page" not in st.session_state or st.session_state.active_page not in (gestion_opts + analitica_opts):
            st.session_state.active_page = gestion_opts[0] if gestion_opts else ""
        if "_nav_g_ver" not in st.session_state:
            st.session_state._nav_g_ver = 0
        if "_nav_a_ver" not in st.session_state:
            st.session_state._nav_a_ver = 0

        active = st.session_state.active_page

        # Radio 1 — Gestión (siempre visible)
        idx_g = gestion_opts.index(active) if active in gestion_opts else None
        page_g = st.radio(
            "nav_g",
            gestion_opts,
            index=idx_g,
            label_visibility="collapsed",
            key=f"_nav_g_{st.session_state._nav_g_ver}",
        )

        # Radio 2 — Analítica (con header de sección antes)
        page_a = None
        if analitica_opts:
            st.markdown('<p class="sidebar-section">Analítica</p>', unsafe_allow_html=True)
            idx_a = analitica_opts.index(active) if active in analitica_opts else None
            page_a = st.radio(
                "nav_a",
                analitica_opts,
                index=idx_a,
                label_visibility="collapsed",
                key=f"_nav_a_{st.session_state._nav_a_ver}",
            )

        # Detectar cambio de sección y resetear el radio opuesto
        new_page = None
        if page_g and page_g != active and page_g in gestion_opts:
            new_page = page_g
            st.session_state._nav_a_ver += 1
        elif page_a and page_a != active and page_a in analitica_opts:
            new_page = page_a
            st.session_state._nav_g_ver += 1

        if new_page:
            st.session_state.active_page = new_page
            st.rerun()

        page = st.session_state.active_page

        st.markdown("<br>", unsafe_allow_html=True)
        if st.button("🚪  Cerrar sesión", use_container_width=True):
            st.session_state.token = None
            st.session_state.user = None
            st.rerun()

    # ── Header ──
    page_label = page.split("  ", 1)[1] if "  " in page else page
    st.markdown(f"""
    <div class="benefit-header">
        <h1 style="font-size:28px;">BENE<span class="blue">FIT</span>
            <span class="subtitle">· {page_label}</span>
        </h1>
    </div>
    """, unsafe_allow_html=True)

    # ── Routing ──
    PAGES = {
        "Resumen": ("modules.resumen", "show", [api_get]),
        "Socios": ("modules.socios", "show", [api_get, api_post, api_put, api_delete]),
        "Membresías y pagos": ("modules.membresias_pagos", "show", [api_get, api_post, api_patch]),
        "Clases y reservas": ("modules.clases_reservas", "show", [api_get, api_post, api_patch]),
        "Ejercicios y rutinas": ("modules.ejercicios", "show", [api_get, api_post]),
        "Check-in": ("modules.checkin", "show", [api_get, api_post]),
        "Notificaciones": ("modules.notificaciones", "show", [api_get, api_post]),
        "Retención y churn": ("modules.analitica_retencion", "show", []),
        "Capacidad y ocupación": ("modules.analitica_capacidad", "show", []),
        "Financiero": ("modules.analitica_financiero", "show", []),
        "Semáforo de socios": ("modules.semaforo", "show", [api_get]),
        "Usuarios": ("modules.usuarios", "show", [api_get, api_post, api_patch]),
        "Configuración": ("modules.configuracion", "show", [api_get, api_patch]),
        "Mi rutina": ("modules.mi_rutina", "show", [api_get]),
    }

    if page_label in PAGES:
        module_name, func_name, args = PAGES[page_label]
        import importlib
        module = importlib.import_module(module_name)
        getattr(module, func_name)(*args)
    else:
        st.info("Seleccioná una sección del menú.")
