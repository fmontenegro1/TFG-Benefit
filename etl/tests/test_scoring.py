"""Tests del scoring de deserción (score_churn).

Ejecutar desde la carpeta etl/:
    python -m pytest tests -v
"""
import copy

import pandas as pd

from pipeline.main import SCORING_CONFIG, calcular_score, clasificar_riesgo, score_churn

# Se usa una copia de la configuración por defecto: los tests no dependen de los
# pesos que el administrador haya cargado en la tabla configuracion.
CFG = copy.deepcopy(SCORING_CONFIG)


def socio(**overrides):
    """Socio "neutro": ningún factor suma ni resta puntos (score = base = 50)."""
    base = {
        "dias_sin_asistir": 5,          # entre 3 y 7 días: sin ajuste
        "dias_para_vencimiento": 15,    # entre 8 y 20 días: sin ajuste
        "tendencia_visitas": 0.0,       # entre -0.5 y 0.3: sin ajuste
        "tiene_deuda": False,
        "ratio_asistencia_clases": 0.0,
        "clases_reservadas_30d": 0,     # sin reservas: el ratio no aplica
        "meses_como_socio": 6.0,        # entre 2 y 12 meses: sin ajuste
    }
    base.update(overrides)
    return base


def test_socio_neutro_queda_en_score_base():
    assert calcular_score(socio(), CFG) == 50
    assert clasificar_riesgo(50, CFG) == "medio"


def test_socio_comprometido_riesgo_bajo():
    # 50 - 12 (asistió hace 1 día) - 5 (vence en 25 días) - 8 (tendencia +50%) - 5 (veterano) = 20
    s = socio(dias_sin_asistir=1, dias_para_vencimiento=25, tendencia_visitas=0.5, meses_como_socio=18)
    assert calcular_score(s, CFG) == 20
    assert clasificar_riesgo(20, CFG) == "bajo"


def test_socio_en_abandono_riesgo_alto_y_tope_100():
    # 50 + 28 + 15 + 12 + 10 + 8 + 8 = 131 -> se acota a 100
    s = socio(dias_sin_asistir=30, dias_para_vencimiento=0, tendencia_visitas=-1.0,
              tiene_deuda=True, ratio_asistencia_clases=0.0, clases_reservadas_30d=4,
              meses_como_socio=1)
    assert calcular_score(s, CFG) == 100
    assert clasificar_riesgo(100, CFG) == "alto"


def test_score_nunca_es_negativo():
    cfg = copy.deepcopy(CFG)
    cfg["score_base"] = 0
    s = socio(dias_sin_asistir=0, dias_para_vencimiento=30, tendencia_visitas=1.0, meses_como_socio=24)
    assert calcular_score(s, cfg) == 0


def test_escalones_de_inactividad():
    casos = {
        22: 50 + 28,  # > 21 días
        15: 50 + 20,  # > 14 días
        8: 50 + 10,   # > 7 días
        2: 50 - 12,   # <= 2 días (bonificación por asistencia reciente)
    }
    for dias, esperado in casos.items():
        assert calcular_score(socio(dias_sin_asistir=dias), CFG) == esperado, f"{dias} días"


def test_limites_de_niveles_y_score_churn_sobre_dataframe():
    assert clasificar_riesgo(70, CFG) == "medio"
    assert clasificar_riesgo(71, CFG) == "alto"
    assert clasificar_riesgo(41, CFG) == "medio"
    assert clasificar_riesgo(40, CFG) == "bajo"
    # El ratio de clases solo penaliza si el socio reservó clases
    df = pd.DataFrame([socio(), socio(ratio_asistencia_clases=0.1, clases_reservadas_30d=5)])
    df = score_churn(df)
    assert list(df["risk_score"]) == [50, 58]
    assert list(df["risk_level"]) == ["medio", "medio"]
