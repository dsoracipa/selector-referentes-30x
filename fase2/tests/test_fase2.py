"""Tests rápidos de la fase 2 (sin red, sin Gemini real): store JSON, ranking, cercanía, términos prohibidos, juez
(es_traduccion, topes, respaldo), tope de análisis por corrida, aviso de cuota con fecha y plan de búsquedas."""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

AQUI = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(AQUI))
sys.path.insert(0, str(AQUI.parent))
import rutas  # noqa: E402

sys.path.insert(0, str(rutas.cargar()["proyecto"]))      # proyecto20x: variable de entorno, config.local.yaml o ../proyecto20x

import corridas as K  # noqa: E402
import ranking  # noqa: E402
from app.gemini_client import GeminiQuotaExhausted  # noqa: E402
from app.models import Script, VideoAnalysis  # noqa: E402
from pasos_andres import (  # noqa: E402
    ContextoGuion, ExtractorMolde, ScriptJudgeAndres, aplicar_topes, cta_pide_comentar, duracion_beats, limpiar_terminos,
    normalizar_rasgos_andres, problemas_de_codigo, sin_rioplatense, solape_con_original, terminos_presentes,
)
from store_json import JsonStateStore  # noqa: E402

PERFIL = json.loads((AQUI / "perfil_andres.json").read_text(encoding="utf-8"))


def test_store_json_persiste(tmp_path):
    p = tmp_path / "s.json"
    s = JsonStateStore(p)
    assert s.get_state("k") is None
    s.set_state("k", "v")
    assert JsonStateStore(p).get_state("k") == "v"
    assert s.winning_channels() == []


def test_store_json_archivo_corrupto(tmp_path):
    p = tmp_path / "s.json"
    p.write_text("{no es json", encoding="utf-8")
    assert JsonStateStore(p).get_state("k") is None


def test_cta_comenta_se_detecta():
    assert cta_pide_comentar("Comenta CLUB y te mandamos la info")
    assert cta_pide_comentar("Escribí «negociación» y te escribimos")
    assert not cta_pide_comentar("guardá este video y seguinos")
    assert not cta_pide_comentar("")


# ---------- ranking y cercanía (H) ----------
def _items():
    base = {"views_per_day": 100.0, "like_rate": 0.05, "x_canal": 1.0}
    todo = dict.fromkeys(ranking.RECETA_LABELS, True)
    nada = dict.fromkeys(ranking.RECETA_LABELS, False)
    return [
        {"video_id": "a", "metricas": dict(base), "receta": nada},
        {"video_id": "b", "metricas": {"views_per_day": 900.0, "like_rate": 0.09, "x_canal": 30.0}, "receta": todo},
        {"video_id": "c", "metricas": {"views_per_day": None, "like_rate": None, "x_canal": None}, "receta": todo},
    ]


def test_ranking_ordena_por_codigo():
    r = ranking.rank(_items())
    assert [x["video_id"] for x in r][0] == "b"
    assert [x["posicion"] for x in r] == [1, 2, 3]
    assert r[0]["puntaje"] == 1.0
    assert {x["video_id"]: x["puntaje"] for x in r}["c"] == 0.5     # sin cercanía: fórmula 50/50
    assert r[0]["puntaje_cercania"] is None


def test_coseno_y_cercania():
    assert ranking.coseno([1, 0], [1, 0]) == pytest.approx(1.0)
    assert ranking.coseno([1, 0], [0, 1]) == pytest.approx(0.0)
    assert ranking.coseno([0, 0], [1, 1]) == 0.0
    refs = [[1, 0], [0.9, 0.1], [0, 1], [-1, 0]]
    # promedio de los 3 mejores cosenos: 1, 0.994..., 0
    esperado = (1 + ranking.coseno([1, 0], [0.9, 0.1]) + 0) / 3
    assert ranking.cercania([1, 0], refs, k=3) == pytest.approx(esperado)
    assert ranking.cercania([1, 0], []) is None


def test_la_cercania_pesa_30_por_ciento():
    # mismas métricas y receta: solo cambia la cercanía
    it = lambda vid, cerc: {"video_id": vid, "metricas": {"views_per_day": 10.0, "like_rate": 0.1, "x_canal": 1.0},
                            "receta": dict.fromkeys(ranking.RECETA_LABELS, True), "cercania": cerc}
    r = ranking.rank([it("lejos", 0.30), it("cerca", 0.80)])
    por = {x["video_id"]: x for x in r}
    assert r[0]["video_id"] == "cerca"
    assert por["cerca"]["puntaje_cercania"] == 1.0 and por["lejos"]["puntaje_cercania"] == 0.0
    base = 0.5 * 0.0 + 0.5 * 1.0       # métricas empatadas: percentil 0 para ambos (nadie es menor); receta completa
    assert por["cerca"]["puntaje"] == pytest.approx(0.7 * base + 0.3 * 1.0, abs=1e-3)
    assert por["lejos"]["puntaje"] == pytest.approx(0.7 * base, abs=1e-3)


def test_numero_en_gancho():
    assert ranking.numero_en_gancho("3 frases que te hacen sonar mejor", "")
    assert ranking.numero_en_gancho("Tres cosas que nadie te dice", "")
    assert ranking.numero_en_gancho("¡Cinco preguntas que NUNCA debés responder!", "")
    assert ranking.numero_en_gancho("Esto cambia todo", "5 tips de comunicación")
    assert not ranking.numero_en_gancho("Un truco para negociar", "Truco")


def test_receta_lee_los_dos_vocabularios():
    viejo = {"rasgos": {"tipo_cta": "comentar", "tipo_gancho": "lista_numerada", "tono": "educativo",
                        "estructura": "lista"}, "hook": "3 cosas"}
    r = ranking.encaje_receta(viejo, "t", vende=False)
    assert r["no_vende"] is False and r["lista_o_checklist"] and r["promesa_o_mito"] and r["audiencia_general"]
    viejo["rasgos"]["tipo_cta"] = "seguir"
    assert ranking.encaje_receta(viejo, "t", vende=False)["no_vende"] is True
    assert ranking.encaje_receta(viejo, "t", vende=None)["no_vende"] is False
    nuevo = {"rasgos": {"hook_tipo": "negación-de-mito", "estructura": "checklist-de-comportamientos",
                        "tono": "divulgativo-profundo", "cta_tipo": "silencio"}, "hook": "Esto no es así"}
    r = ranking.encaje_receta(nuevo, "t", vende=False)
    assert r["promesa_o_mito"] and r["lista_o_checklist"] and r["audiencia_general"] and r["no_vende"]


def test_idioma_titulo():
    assert ranking.idioma_titulo("Cómo responder cuando te interrumpen") == "es"
    assert ranking.idioma_titulo("How to respond when the car dealer asks you these questions") == "en"


def test_rasgos_del_vault_se_normalizan():
    voc = PERFIL["vocabulario_rasgos"]
    r = normalizar_rasgos_andres({"hook_tipo": "promesa", "estructura": "inventada", "tono": "técnico"}, voc)
    assert r["hook_tipo"] == "promesa" and r["tono"] == "técnico"
    assert r["estructura"] == "otro" and r["estructura_detalle"] == "inventada"
    assert "tema" not in r and "zona_corporal" not in r           # nada de gimnasio


# ---------- guiones: chequeos de código ----------
def _script(cta="guardá este video y seguinos", dur=(10, 15, 20), voz="texto nuevo y distinto por completo aquí", extra=None):
    beats = [{"beat": str(i), "duracion_seg": d, "lo_que_se_oye": voz, **(extra or {})} for i, d in enumerate(dur)]
    return Script(hook="Hook propio", cta=cta, desarrollo=beats,
                  formato={"tipo_visual": "persona_a_camara", "audio": "voz_a_camara"},
                  adaptacion_formato={"se_mantiene": "x", "cambia": "nada", "por_que": "igual"})


def _analisis(transcript="otra cosa completamente diferente que se dijo en el original"):
    return VideoAnalysis(transcript=transcript,
                         formato={"tipo_visual": "persona_a_camara", "audio": "voz_a_camara"})


def test_guion_sano_sin_problemas():
    assert problemas_de_codigo(_analisis(), _script()) == []
    assert duracion_beats(_script()) == 45


def test_guion_con_cta_comenta_o_duracion_mala():
    assert any("CTA" in p for p in problemas_de_codigo(_analisis(), _script(cta="Comenta CLAVE y te escribo")))
    assert any("30 y 60" in p for p in problemas_de_codigo(_analisis(), _script(dur=(5, 5))))


def test_guion_que_copia_el_original():
    orig = "las personas inteligentes responden unicamente lo que les es preguntado siempre"
    s = _script(voz="las personas inteligentes responden unicamente lo que les es preguntado siempre")
    assert solape_con_original(s, orig) > 0.5
    assert any("copia" in p for p in problemas_de_codigo(_analisis(orig), s))


# ---------- E: términos del mundo original ----------
TERMINOS_CAREDGE = ["carro", "coche", "auto", "concesionario", "parte de pago", "financiado", "vendedor de carros"]


def test_terminos_presentes_con_plural_genero_y_tildes():
    assert terminos_presentes("Fui al Concesionario y vi dos carros", TERMINOS_CAREDGE) == ["carro", "concesionario"]
    assert terminos_presentes("¿Entregas algo en PARTE DE PAGO?", TERMINOS_CAREDGE) == ["parte de pago"]
    assert terminos_presentes("la concesionaria", TERMINOS_CAREDGE) == ["concesionario"]       # género
    assert terminos_presentes("financiaron todo", ["financiar"]) == ["financiar"]              # verbo largo: también sus derivados
    assert terminos_presentes("el financiamiento", ["financiar"]) == ["financiar"]
    assert terminos_presentes("un cliente, un jefe y un inversionista", TERMINOS_CAREDGE) == []
    assert terminos_presentes("autoridad y autonomía", ["auto"]) == []                         # palabra completa, no prefijo


def test_limpiar_terminos_quita_genericos_y_palabras_de_andres():
    permitidas = PERFIL["mundo_de_andres"]["palabras_permitidas"]
    out = limpiar_terminos(["Carro", "carro", "preguntas", "jefe", "cliente", "parte de pago", "ab"], permitidas)
    assert out == ["carro", "parte de pago"]


GUION_TRADUCIDO = {   # fixture: el guion de CarEdge tal como salió en la ronda 1 (traduce el original)
    "hook": "¡Cinco preguntas que NUNCA debés responder en el concesionario!",
    "beats": ["Primera: ¿Cuál es tu presupuesto mensual? Lo único que importa es el precio del carro.",
              "Segunda: ¿Tenés algo para entregar como parte de pago?",
              "Tercera: ¿Vas a pagar de contado o financiado?"],
}


def _script_traducido():
    return Script(hook=GUION_TRADUCIDO["hook"], cta="guardá este video y seguinos",
                  desarrollo=[{"beat": f"r{i}", "duracion_seg": 12, "lo_que_se_oye": t, "angulo": "autoridad",
                               "situacion": "x"} for i, t in enumerate(GUION_TRADUCIDO["beats"])],
                  formato={"tipo_visual": "persona_a_camara", "audio": "voz_a_camara"},
                  adaptacion_formato={"se_mantiene": "x", "cambia": "nada", "por_que": "igual"})


def _script_transpuesto():
    beats = [("Tu jefe te pide una cifra en la reunión", "autoridad", "Reunión con tu jefe: ¿cuánto crees que te deberían pagar?"),
             ("Un inversionista pregunta tu valoración", "silencio", "Inversionista: ¿cuál es tu valoración?"),
             ("El cliente pregunta el mínimo que aceptas", "precisión", "Cliente: ¿cuál es tu mejor precio?")]
    return Script(hook="¡Tres preguntas que NUNCA debés responder primero en una negociación!", cta="guardá este video y seguinos",
                  desarrollo=[{"beat": n, "duracion_seg": 12, "lo_que_se_oye": t, "angulo": a, "situacion": t}
                              for n, a, t in beats],
                  formato={"tipo_visual": "persona_a_camara", "audio": "voz_a_camara"},
                  adaptacion_formato={"se_mantiene": "x", "cambia": "nada", "por_que": "igual"})


def _ctx():
    return ContextoGuion(TERMINOS_CAREDGE, ["autoridad", "silencio", "precisión", "respeto"],
                         PERFIL["voz"]["marcadores_rioplatenses_prohibidos"])


def test_el_codigo_bloquea_el_guion_que_traduce():
    p = problemas_de_codigo(_analisis(), _script_traducido(), _ctx())
    assert any("mundo del original" in x and "concesionario" in x for x in p)
    assert problemas_de_codigo(_analisis(), _script_transpuesto(), _ctx()) == []


def test_cada_beat_debe_decir_su_angulo():
    s = _script_transpuesto()
    del s.desarrollo[1]["angulo"]
    assert any("ángulo" in x for x in problemas_de_codigo(_analisis(), s, _ctx()))
    s.desarrollo[1]["angulo"] = "cosa rara"
    assert any("ángulo" in x for x in problemas_de_codigo(_analisis(), s, _ctx()))
    s.desarrollo[1]["angulo"] = "otro: valoración"
    assert problemas_de_codigo(_analisis(), s, _ctx()) == []


def test_marcadores_rioplatenses_se_detectan():
    s = _script_transpuesto()
    s.desarrollo[0]["lo_que_se_oye"] = "Che, boludo, esto es un quilombo"
    assert any("rioplatenses" in x for x in problemas_de_codigo(_analisis(), s, _ctx()))


def test_el_juez_no_llama_rioplatense_a_andres():
    c = "Buen ritmo. El tono es rioplatense natural. Mejora el cierre."
    assert "rioplatense" not in sin_rioplatense(c).lower()
    assert "Mejora el cierre" in sin_rioplatense(c)
    assert "caleño" in PERFIL["quien_es"].lower() and "caleño" in PERFIL["origen"].lower()


# ---------- F y G: juez con es_traduccion, topes y respaldo ----------
class FalsoGemini:
    """Cliente falso: responde según el modelo. `respuestas`: {modelo: str | Exception}."""

    def __init__(self, respuestas):
        self.respuestas = respuestas
        self.llamadas = []
        self.prompts = []

    def generate_text(self, model, prompt, *, json_mode=False):
        self.llamadas.append(model)
        self.prompts.append(prompt)
        r = self.respuestas[model]
        if isinstance(r, Exception):
            raise r
        return r


def _juez(client):
    return ScriptJudgeAndres(client, "modelo-grande", "modelo-lite", PERFIL)


EXT = {"terminos_prohibidos": TERMINOS_CAREDGE, "molde": {}}
ANG = ["autoridad", "silencio", "precisión"]
C0 = SimpleNamespace(video_id="v")


def test_es_traduccion_topa_la_nota_en_4():
    resp = json.dumps({"score": 9, "es_traduccion": True, "comentario": "Muy buen guion."})
    j = _juez(FalsoGemini({"modelo-grande": resp})).score(C0, _analisis(), _script_transpuesto(), EXT, ANG)
    assert j["nota"] == 4 and j["es_traduccion"] is True
    assert any("es_traduccion" in t for t in j["topes"])


def test_juez_recibe_la_transcripcion_del_original():
    cli = FalsoGemini({"modelo-grande": json.dumps({"score": 8, "es_traduccion": False, "comentario": "ok"})})
    _juez(cli).score(C0, _analisis("TRANSCRIPCION-UNICA-DEL-ORIGINAL"), _script_transpuesto(), EXT, ANG)
    assert "TRANSCRIPCION-UNICA-DEL-ORIGINAL" in cli.prompts[0] and "es_traduccion" in cli.prompts[0]
    assert "NO lo llames rioplatense" in cli.prompts[0]


def test_guion_traducido_queda_frenado_por_codigo_y_por_el_tope_del_juez():
    # el juez blando le pone 9 y dice que NO es traducción: el código lo frena igual
    resp = json.dumps({"score": 9, "es_traduccion": False, "comentario": "Todo bien."})
    j = _juez(FalsoGemini({"modelo-grande": resp})).score(C0, _analisis(), _script_traducido(), EXT, ANG)
    assert j["es_traduccion"] is True            # usa palabras del original: es traducción por definición
    assert j["nota"] <= 3                        # además hay problema de código
    assert j["nota"] < 7                         # => se reescribe
    # y el guion transpuesto sí pasa
    ok = _juez(FalsoGemini({"modelo-grande": resp})).score(C0, _analisis(), _script_transpuesto(), EXT, ANG)
    assert ok["nota"] == 9 and ok["es_traduccion"] is False and ok["problemas"] == []


def test_aplicar_topes():
    assert aplicar_topes(9, True, []) == (4, ["es_traduccion: tope 4"])
    assert aplicar_topes(9, False, ["x"])[0] == 3
    assert aplicar_topes(9, True, ["x"])[0] == 3
    assert aplicar_topes(2, True, [])[0] == 2
    assert aplicar_topes(None, True, ["x"]) == (None, [])


def test_juez_vuelve_al_lite_si_se_agota_la_cuota_del_principal():
    lite = json.dumps({"score": 8, "es_traduccion": False, "comentario": "ok"})
    cli = FalsoGemini({"modelo-grande": GeminiQuotaExhausted("cuota diaria agotada en modelo-grande"), "modelo-lite": lite})
    juez = _juez(cli)
    j = juez.score(C0, _analisis(), _script_transpuesto(), EXT, ANG)
    assert j["modelo"] == "modelo-lite" and "cuota diaria agotada" in j["fallback"]
    assert cli.llamadas == ["modelo-grande", "modelo-lite"] and len(juez.fallbacks) == 1
    # falla de otro tipo (modelo inexistente): también vuelve al lite y lo anota
    cli = FalsoGemini({"modelo-grande": RuntimeError("404 model not found"), "modelo-lite": lite})
    j = _juez(cli).score(C0, _analisis(), _script_transpuesto(), EXT, ANG)
    assert j["modelo"] == "modelo-lite" and "falló" in j["fallback"]


def test_extractor_descarta_palabras_de_andres_y_pide_minimo():
    class Cli:
        def generate_text(self, model, prompt, json_mode=False):
            return json.dumps({"terminos_originales": ["carro", "jefe", "preguntas", "concesionario", "parte de pago"],
                               "molde": {"forma_del_gancho": "N preguntas que nunca respondes", "n_puntos": "5"}})
    c = SimpleNamespace(video_id="v", title="t")
    r = ExtractorMolde(Cli(), "m", PERFIL).extraer(c, VideoAnalysis(summary="s", transcript="t"))
    assert r["terminos_prohibidos"] == ["carro", "concesionario", "parte de pago"] and r["molde"]["n_puntos"] == 5

    class Pobre(Cli):
        def generate_text(self, model, prompt, json_mode=False):
            return json.dumps({"terminos_originales": ["carro"], "molde": {"forma_del_gancho": "x"}})
    with pytest.raises(ValueError):
        ExtractorMolde(Pobre(), "m", PERFIL).extraer(c, VideoAnalysis())


# ---------- tope de análisis POR CORRIDA ----------
def _cs(n, canal=None):
    return [SimpleNamespace(video_id=f"v{i}", channel_id=canal or f"c{i}") for i in range(n)]


def test_tope_de_analisis_es_por_corrida_no_en_total():
    cands = _cs(10)
    ya = {f"v{i}" for i in range(8)}        # ya hay 8 analizados (el viejo tope total daba 0 nuevos)
    out = K.elegir_para_analizar(cands, ya, set(), lambda xs: xs, max_por_corrida=4)
    assert [c.video_id for c in out] == ["v8", "v9"]            # solo quedan 2 sin analizar
    out = K.elegir_para_analizar(_cs(12) + [SimpleNamespace(video_id="n1", channel_id="x")], ya, set(), lambda xs: xs, 4)
    assert len(out) == 4 and not ({c.video_id for c in out} & ya)   # tope 4 aunque ya hubiera 8; nunca repite
    # una segunda corrida con otros 4 sin analizar vuelve a analizar 4
    assert len(K.elegir_para_analizar(_cs(20), ya | {"v8", "v9", "v10", "v11"}, set(), lambda xs: xs, 4)) == 4


def test_los_de_esta_corrida_van_primero_y_max_2_por_canal():
    cands = _cs(6) + [SimpleNamespace(video_id="nuevo", channel_id="z")]
    out = K.elegir_para_analizar(cands, set(), {"nuevo"}, lambda xs: xs, 3)
    assert out[0].video_id == "nuevo"
    mismo = _cs(5, canal="igual")
    assert len(K.elegir_para_analizar(mismo, set(), set(), lambda xs: xs, 5)) == 2


# ---------- aviso de cuota con fecha ----------
def test_aviso_de_cuota_caduca_al_dia_siguiente(tmp_path):
    p = tmp_path / "cuota_agotada.json"
    hoy = datetime(2026, 12, 11, 15, 0, tzinfo=timezone.utc)
    assert K.cuota_vigente(p, hoy) is False                       # no existe
    K.marcar_cuota(p, ["gemini-3.5-flash-lite"], hoy)
    assert json.loads(p.read_text(encoding="utf-8"))["fecha"] == "2026-12-11"
    assert K.cuota_vigente(p, hoy) is True                        # el mismo día se respeta
    assert K.cuota_vigente(p, hoy + timedelta(hours=2)) is True
    assert K.cuota_vigente(p, hoy + timedelta(days=1)) is False   # al día siguiente se ignora...
    assert not p.exists()                                         # ...y se borra


def test_aviso_de_cuota_viejo_sin_fecha_se_ignora(tmp_path):
    p = tmp_path / "cuota_agotada.json"
    p.write_text(json.dumps({"cuando": "2026-12-09T00:00:00+00:00"}), encoding="utf-8")   # formato viejo: sin fecha
    assert K.cuota_vigente(p, datetime(2026, 12, 11, tzinfo=timezone.utc)) is False
    p.write_text("{roto", encoding="utf-8")
    assert K.cuota_vigente(p) is False


def test_el_dia_de_cuota_cambia_a_medianoche_del_pacifico():
    assert K.hoy_cuota(datetime(2026, 12, 11, 7, 59, tzinfo=timezone.utc)) == "2026-12-10"
    assert K.hoy_cuota(datetime(2026, 12, 11, 8, 0, tzinfo=timezone.utc)) == "2026-12-11"


# ---------- búsquedas que crecen solas ----------
def test_plan_de_busquedas_sin_repetir_y_2_por_region():
    pool = [f"query nueva {i}" for i in range(12)]
    usadas = {K.clave("Query Nueva 0"), K.clave("query nueva 1")}
    plan = K.plan_busquedas({}, pool, usadas, 10)
    assert len(plan) == 10 and all(t is None for _, _, t in plan)
    assert [q for _, q, _ in plan][:2] == ["query nueva 2", "query nueva 3"]
    from collections import Counter
    assert set(Counter(r for r, _, _ in plan).values()) == {2}     # 10 búsquedas = 2 por región
    assert len({K.clave(q) for _, q, _ in plan}) == 10


def test_plan_continua_paginas_guardadas_cuando_no_quedan_queries_nuevas():
    estado = {"yt_page::cómo hablar con autoridad": "TOKEN1", "yt_page::CO::negociar tips": "TOKEN2",
              "yt_page::agotada": "", "yt_page::how to speak": "TOKEN3", "yt_query_index": "0"}
    plan = K.plan_busquedas(estado, ["ya usada"], {K.clave("ya usada")}, 5)
    assert plan[0] == ("CO", "negociar tips", "TOKEN2")             # primero las de región
    assert ("agotada" not in [q for _, q, _ in plan])               # las páginas agotadas no se repiten
    assert {q for _, q, _ in plan} == {"negociar tips", "cómo hablar con autoridad", "how to speak"}
    assert plan[1][1] == "cómo hablar con autoridad" and plan[1][2] == "TOKEN1" and plan[1][0] is None   # español antes que inglés


def test_queries_de_tags_filtra_genericos_y_ordena_por_frecuencia():
    tags = {"a": ["shorts", "negociación", "liderazgo"], "b": ["negociación", "persuasion tips"], "c": ["negociación", "viral"]}
    qs = K.queries_de_tags(tags)
    assert qs[0] == "negociación comunicación" and "persuasion tips" in qs
    assert not any("shorts" in q or "viral" in q for q in qs)
    assert K.tags_de_snippet({"tags": ["Persuasión"], "title": "Hola #Ventas", "description": "#ventas más"}) == ["persuasión", "ventas"]


# ---------- A3: el guion busca seguidores ----------
def test_cta_solo_de_seguir_o_vacio():
    from pasos_andres import cta_valido, vende_en_el_guion
    assert cta_valido("") and cta_valido("guardá este video y seguinos") and cta_valido("Seguime para más")
    assert not cta_valido("Comenta CLUB y te mandamos la info")
    assert not cta_valido("Aplica a nuestro programa en el link")
    assert not cta_valido("Compartilo con tus amigos")            # ni seguir ni vacío
    s = _script_transpuesto()
    s.cta = "Aplica ya al Inmersivo 30X"
    assert any("cierre" in x or "CTA" in x for x in problemas_de_codigo(_analisis(), s, _ctx()))
    assert vende_en_el_guion(s) == ["aplica ya", "inmersivo"] or "inmersivo" in vende_en_el_guion(s)
    s = _script_transpuesto()
    s.desarrollo[0]["lo_que_se_oye"] = "En Rappi y en 30X he visto esto muchas veces"      # mencionar su experiencia no es vender
    assert problemas_de_codigo(_analisis(), s, _ctx()) == []
    s.desarrollo[1]["texto_en_pantalla"] = "Inscríbete al programa 30X"
    assert any("vende un programa" in x for x in problemas_de_codigo(_analisis(), s, _ctx()))


def test_guion_con_cta_de_comentar_queda_topado_por_el_juez():
    resp = json.dumps({"score": 9, "es_traduccion": False, "comentario": "ok"})
    s = _script_transpuesto()
    s.cta = "Comenta GUION y te lo mando"
    j = _juez(FalsoGemini({"modelo-grande": resp})).score(C0, _analisis(), s, EXT, ANG)
    assert j["nota"] <= 3


def test_queries_de_tags_ignora_el_nombre_del_canal():
    tags = {"a": ["vinh giang", "negociación", "giang", "askvinh"], "b": ["vinhgiang", "negociación"]}
    qs = K.queries_de_tags(tags, canales={"a": "Vinh Giang", "b": "Vinh Giang"})
    assert qs == ["negociación comunicación"]


def test_los_shorts_en_espanol_se_analizan_primero():
    cands = [SimpleNamespace(video_id=f"en{i}", channel_id=f"c{i}", title="How to talk") for i in range(3)] + [
        SimpleNamespace(video_id="es_viejo", channel_id="x", title="Cómo hablar"),
        SimpleNamespace(video_id="es_nuevo", channel_id="y", title="Cómo negociar")]
    es = lambda c: c.title.startswith("Cómo")
    out = K.elegir_para_analizar(cands, set(), {"es_nuevo", "en0"}, lambda xs: xs, 3, preferir=es)
    assert [c.video_id for c in out] == ["es_nuevo", "es_viejo", "en0"]     # español (nuevo, luego viejo), luego inglés nuevo


def test_las_busquedas_de_angulos_no_se_acaban_en_la_primera_corrida():
    ang = {"bigramas": [{"termino": "resta autoridad"}], "unigramas": [{"termino": "autoridad"}, {"termino": "silencio"}]}
    combos = K.combos_angulos(ang, ["{a} comunicación", "{a} liderazgo"])
    assert combos == ["resta autoridad comunicación", "silencio comunicación", "resta autoridad liderazgo", "silencio liderazgo"]
    usadas = {K.clave(q) for q in combos[:2]}
    plan = K.plan_busquedas({}, combos, usadas, 10)
    assert [q for _, q, _ in plan] == combos[2:]                  # la siguiente corrida sigue con lo que no se usó
    assert K.queries_de_tags({"a": ["communication", "negociación"]}, maximo=5) == ["negociación comunicación", "communication"]
