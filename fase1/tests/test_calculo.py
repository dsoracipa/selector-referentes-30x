import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import calculo as C  # noqa: E402
import vault  # noqa: E402

CFG_COM = {
    "patrones_caption": [r"\bcomenta(r|me|nos|lo)?\b", r"\bescrib(e|i)\b.{0,80}\bcomentario"],
    "cta_tipos_vault": ["comentar-palabra"],
}


def test_percentil_extremos_y_nan():
    p = C.percentil([10, 20, 30, 40, np.nan])
    assert p.iloc[0] == 0 and p.iloc[3] == 100
    assert p.iloc[1] == pytest.approx(100 / 3)
    assert np.isnan(p.iloc[4])


def test_percentil_empates_comparten_valor():
    p = C.percentil([5, 5, 9])
    assert p.iloc[0] == p.iloc[1] == 25.0 and p.iloc[2] == 100


def test_retencion_recortada_y_sin_duracion():
    r = C.retencion([30000, 5000, 1000, 8000], [20, 20, np.nan, 0])
    assert r.iloc[0] == 1.0          # 30 s en un video de 20 s: recorta a 1
    assert r.iloc[1] == pytest.approx(0.25)
    assert np.isnan(r.iloc[2]) and np.isnan(r.iloc[3])


def test_comentarios_pedidos_se_detectan():
    pats = C.compilar_patrones(CFG_COM["patrones_caption"])
    args = (pats, CFG_COM["cta_tipos_vault"])
    assert C.pide_comentar("Comentá NEXT y te mando el link", None, *args)
    assert C.pide_comentar("Escribí LIBRO en los comentarios", None, *args)
    assert C.pide_comentar("sin pedido", "comentar-palabra", *args)
    assert not C.pide_comentar("Te dejo los artículos en el primer comentario.", "link-en-comentario", *args)
    assert not C.pide_comentar(None, None, *args)


def _fila(caption, cta, comments):
    return {"views": 1000, "reach": 1000, "likes": 10, "comments": comments, "saved": 5, "shares": 5,
            "avg_watch_time_ms": 10000, "skip_rate": 50.0, "duration_s": 20.0, "caption": caption, "cta_tipo": cta}


def test_castigo_a_comentarios_pedidos():
    cfg = {"comentarios": {**CFG_COM, "factor_pide_comentar": 0.5}}
    df = pd.DataFrame([_fila("comenta YA", None, 100), _fila("hola", None, 100)])
    out = C.calcular_senales(df, cfg, pd.Series([1000.0, 1000.0]))
    assert out["comentarios_bruto"].iloc[0] == out["comentarios_bruto"].iloc[1] == pytest.approx(0.1)
    assert out["comentarios"].iloc[0] == pytest.approx(0.05)
    assert out["comentarios"].iloc[1] == pytest.approx(0.10)


def test_agrupar_reposts_une_copias_y_deja_aparte_lo_distinto():
    base = "la forma mas alta de inteligencia no es el coeficiente intelectual no es la logica"
    pref = [base, base[:-3] + "xyz", "tres negocios que yo no arrancaria en este dos mil veintiseis soy andres", "hola"]
    g = C.agrupar_reposts(pref, 0.9, 40)
    assert g[0] == g[1] and g[2] != g[0] and g[3] != g[0]


def test_resolver_reposts_deja_la_mejor_y_cuenta_versiones():
    t = "La forma más alta de inteligencia no es el coeficiente intelectual, no es la lógica. Es la curiosidad."
    df = pd.DataFrame({"id": ["a", "b", "c"], "views": [147.0, 3280899.0, 500.0],
                       "transcripcion": [t, t, "Otro video completamente distinto con otro comienzo y mucho texto más."]})
    reps, desc, grupos = C.resolver_reposts(df, 80, 0.9, 40)
    assert set(reps["id"]) == {"b", "c"} and list(desc["id"]) == ["a"]
    fila = reps[reps["id"] == "b"].iloc[0]
    assert fila["n_versiones"] == 2 and fila["vistas_peor_version"] == 147
    assert len(grupos) == 1


def test_puntaje_renormaliza_sin_duracion():
    pesos = {"a": 0.5, "b": 0.3, "c": 0.2}
    pcts = pd.DataFrame({"a": [100.0, 100.0], "b": [50.0, 50.0], "c": [np.nan, 0.0]})
    p = C.puntaje_ponderado(pcts, pesos)
    assert p.iloc[0] == pytest.approx((0.5 * 100 + 0.3 * 50) / 0.8)   # sin 'c': pesos re-normalizados
    assert p.iloc[1] == pytest.approx(0.5 * 100 + 0.3 * 50)           # con 'c' = 0: suma de pesos 1


def test_mejor_tema_respeta_minimo_y_excluye_otro():
    rng = np.random.default_rng(0)
    filas = []
    for tema, n, base in [("A", 12, 60), ("B", 12, 40), ("otro", 30, 99), ("chico", 5, 100)]:
        for _ in range(n):
            filas.append({"tema_principal": tema, "puntaje": base + rng.normal(0, 3), "alcance_ajustado": 1.0,
                          "compartidos": 0.01, "guardados": 0.01})
    cfg = {"temas": {"excluir": ["otro"], "minimo_videos": 10, "top_fraccion": 0.2,
                     "indice": {"puntaje_mediano": 0.5, "pct_top": 0.3, "consistencia": 0.2}}}
    tab, _ = C.tabla_temas(pd.DataFrame(filas), cfg)
    assert list(tab["tema"]) == ["A", "B"]      # 'otro' excluido y 'chico' (n=5) fuera
    assert tab.loc[0, "posicion"] == 1


def test_lectura_margen():
    cfg = {"temas": {"margen": {"claro": 0.9, "moderado": 0.7}}}
    assert C.lectura_margen(0.95, cfg) == "claro"
    assert C.lectura_margen(0.75, cfg) == "moderado"
    assert C.lectura_margen(0.55, cfg).startswith("chico")


def test_parsear_nota_del_vault():
    texto = ("---\nid: 123\nduration_s: 30.5\ntema_principal: mentalidad\ntemas_secundarios: [a, b]\n"
             "formato: lista\n---\n\n# Un título\n\n- **Hashtags del caption**: #Negocios #startup\n\n"
             "## Insights\n- uno\n- dos\n\n## Quotable\n\n> Una frase\n")
    n = vault.parsear_nota(texto)
    assert n["id"] == "123" and n["titulo"] == "Un título"
    assert n["hashtags"] == ["negocios", "startup"] and n["insights"] == ["uno", "dos"]
    assert n["quotable"] == "Una frase" and n["temas_secundarios"] == ["a", "b"]


# ---------- A: videos que venden ----------
CFG_VENTAS = {
    "programas_ignorar": ["ninguno", "otro"], "cta_tipos": ["comentar-palabra", "link-en-bio"],
    "objetivos": ["vender-programa"], "enfoques": ["promocional"], "formatos": ["anuncio"],
    "patrones_texto": [r"\bcomenta(r|me|nos)?\s+[«\"']?\w+[»\"']?\s+(y|para)\b",
                       r"\baplic(a|ar|ad)\s+(a|al|ya|ahora|aqui)\b.{0,60}\b(30x|programa|next)\b",
                       r"\blink en (la )?bio\b"],
}


def _vf(**kw):
    base = {"menciona_programa": "ninguno", "cta_tipo": "seguir", "objetivo": "autoridad", "enfoque": "educativo",
            "formato": "monólogo-a-cámara", "caption": "Tres frases para que te respeten", "cta_literal": "seguinos"}
    base.update(kw)
    return base


def test_marca_videos_que_venden_por_cada_senal():
    df = pd.DataFrame([
        _vf(),                                                           # educativo: no vende
        _vf(menciona_programa="Next-Fellowship"),                         # programa
        _vf(cta_tipo="comentar-palabra"),                                 # CTA
        _vf(caption="Aplica a Next si quieres entrar"),                   # texto "aplica a ... next"
        _vf(caption="Comenta CLUB y te mandamos la info"),                # texto "comenta X y"
        _vf(cta_literal="Te dejo el link en bio"),                        # link de venta
        _vf(menciona_programa="otro"),                                    # 'otro' no cuenta solo
        _vf(caption="Comenta lo que piensas abajo"),                      # comentario genérico: no vende
    ])
    out = C.marcar_ventas(df, CFG_VENTAS)
    assert list(out["vende"]) == [False, True, True, True, True, True, False, False]
    assert "programa: Next-Fellowship" in out["vende_motivo"].iloc[1]
    assert out["vende_motivo"].iloc[0] == ""


# ---------- B: ángulos ----------
def _doc(titulo, ins=()):
    return {"titulo": titulo, "caption": "", "insights": list(ins)}


def test_angulos_sacan_lo_sobrerrepresentado_en_los_mejores():
    mejores = pd.DataFrame([_doc("Cómo hablarle a tu jefe en una reunión"), _doc("Tu jefe te interrumpe en la reunión"),
                            _doc("Autoridad con tu jefe", ["la reunión se gana con silencio"])])
    resto = pd.DataFrame([_doc(f"Consejos de ventas número {i}", ["cierra la venta"]) for i in range(30)]
                         + [_doc("La reunión de ventas")])
    a = C.calcular_angulos(mejores, resto, stop_extra=["consejos"], minimo_docs=2, minimo_z=1.0)
    terminos = [x["termino"] for x in a["unigramas"]]
    assert "jefe" in terminos and "reunión" in terminos
    assert "ventas" not in terminos and "consejos" not in terminos
    assert terminos.index("jefe") <= terminos.index("reunión")      # 3 de 3 (jefe) vs 3 de 3 (reunión): ambos arriba
    assert any(x["termino"] == "jefe reunión" or "jefe" in x["termino"] for x in a["bigramas"]) or a["bigramas"] == []


def test_angulos_ignoran_hashtags_y_exigen_minimo_de_documentos():
    mejores = pd.DataFrame([{"titulo": "Una sola vez rarísimo", "caption": "#startup #startup", "insights": []},
                            {"titulo": "Otra cosa", "caption": "#startup", "insights": []}])
    resto = pd.DataFrame([_doc("nada que ver")] * 20)
    a = C.calcular_angulos(mejores, resto, minimo_docs=2, minimo_z=0.0)
    assert all(x["termino"] != "startup" for x in a["unigramas"])   # hashtags fuera
    assert all(x["docs_mejores"] >= 2 for x in a["unigramas"])


def test_queries_desde_angulos_no_repite_ni_cubre_dos_veces():
    ang = {"bigramas": [{"termino": "resta autoridad"}], "unigramas": [{"termino": "autoridad"}, {"termino": "silencio"}]}
    q = C.queries_desde_angulos(ang, ["{a} comunicación", "{a} negociación"], maximo=5)
    assert q == ["resta autoridad comunicación", "silencio negociación"]


# ---------- C: número en la primera frase ----------
def test_numero_en_primera_frase():
    assert C.numero_en_primera_frase("3 frases que te respetan. Y luego hay más.")
    assert C.numero_en_primera_frase("Tres cosas que nadie te dice. Hola")
    assert not C.numero_en_primera_frase("Hola a todos. Hoy son 3 cosas.")     # el número va en la segunda frase
    assert not C.numero_en_primera_frase("", "Sin número aquí")
    assert C.numero_en_primera_frase("", "5 errores al hablar")                 # sin transcripción usa el título


def test_efecto_rasgo_usa_puntaje_y_alcance():
    df = pd.DataFrame({"r": ["sí", "sí", "no", "no"], "puntaje": [60.0, 80.0, 40.0, 20.0],
                       "alcance_ajustado": [2.0, 4.0, 1.0, 1.0], "compartidos": [0.02, 0.04, 0.01, 0.01]})
    e = C.efecto_rasgo(df, "r")
    assert e["puntaje_con"] == 70 and e["puntaje_sin"] == 30
    assert e["razon_compartidos"] == pytest.approx(3.0)
