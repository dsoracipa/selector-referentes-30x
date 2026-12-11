"""Parte 2 del reto 30X: Shorts virales de comunicación/persuasión + guion TRANSPUESTO para Andrés Bilbao.

Reusa la "máquina de referentes" (proyecto20x\\app) SIN modificarla y SIN usar su Supabase:
  YouTubeSource (búsqueda, rotación, Latam, Short <= 180 s), ThresholdViralFilter, metrics,
  GeminiClient. El juez de nicho, el analizador, el extractor de molde, el guionista y el juez de guion
  son propios (pasos_andres.py) con el perfil de Andrés.

Etapas (un proceso a la vez):
  python runner.py --etapa buscar     # YouTube: búsquedas NUEVAS en español desde los ángulos de Andrés + filtro viral
  python runner.py --etapa analizar   # juez de nicho (título, por lotes) -> análisis (vocabulario de Andrés) -> juez
  python runner.py --etapa moldes     # E: términos del mundo original (en español) + molde abstracto
  python runner.py --etapa cercania   # H: embeddings del Short vs los mejores videos del tema de Andrés
  python runner.py --etapa guiones    # D/F/G: guion que TRANSPONE + juez (con transcripción y es_traduccion)
  python runner.py --etapa informe     # ranking en código + JSON + HTML
  python runner.py                     # todo, en ese orden

Todo se guarda en fase2\\estado\\ y se reanuda sin repetir llamadas ya hechas.
Las llaves se leen del .env de proyecto20x; nunca se imprimen ni se copian.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))
import rutas  # noqa: E402

R = rutas.exigir()            # revisa proyecto20x, posts.csv, vault y llaves; si falta algo lo dice en español y sale
PROYECTO = R["proyecto"]
ESTADO = AQUI / "estado"
SALIDA = R["salida"] / "fase2"
SEMILLAS = R["salida"] / "semillas.json"

sys.path.insert(0, str(PROYECTO))
sys.path.insert(0, str(AQUI))

from app.config import Config  # noqa: E402
from app.gemini_client import GeminiQuotaExhausted  # noqa: E402
from app.metrics import compute_metrics  # noqa: E402
from app.models import Candidate, RunStats, VideoAnalysis  # noqa: E402
from app.queries import FixedQueryPlanner  # noqa: E402
from app.viral_filter import ThresholdViralFilter  # noqa: E402
from app.youtube_source import YouTubeSource  # noqa: E402

import corridas as K  # noqa: E402
import ranking  # noqa: E402
from pasos_andres import (  # noqa: E402
    MIN_NOTA, AnalizadorAndres, ExtractorMolde, limpiar_terminos, NicheJudgeAndres, ScriptJudgeAndres, ScriptWriterAndres,
    ThrottledGemini, norm, terminos_presentes, texto_del_guion,
)
from store_json import JsonStateStore  # noqa: E402

log = logging.getLogger("fase2")
MAX_ANALIZAR_DEF = 4        # análisis como máximo POR CORRIDA (no en total)
MAX_INTENTOS = 3            # escribir -> juzgar -> reescribir, como máximo 3 veces por video
MODELO_JUEZ_PRINCIPAL = "gemini-3.8-flash"   # G: ~20 llamadas gratis al día; si falla, vuelve al lite
TOPE_GEMINI_DEF = 90


# ---------- utilidades de estado ----------
def leer(nombre: str, defecto):
    """Lee un JSON de estado/ (o el valor por defecto si no existe)."""
    p = ESTADO / nombre
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return defecto


def guardar(nombre: str, datos) -> None:
    """Guarda un JSON en estado/."""
    ESTADO.mkdir(parents=True, exist_ok=True)
    (ESTADO / nombre).write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")


def cand_de(d: dict) -> Candidate:
    return Candidate(**d)


def analisis_de(d: dict) -> VideoAnalysis:
    return VideoAnalysis(**d)


def cfg_y_clientes(cfg: Config):
    faltan = cfg.missing_secrets(need_gemini=True, need_youtube=True, need_db=False)
    if faltan:
        raise SystemExit(f"faltan llaves en el .env de proyecto20x: {faltan}")


def semillas() -> dict:
    """Lee salida/semillas.json, que deja la fase 1."""
    return json.loads(SEMILLAS.read_text(encoding="utf-8"))["temas"][0]


def angulos_de_andres() -> list[str]:
    """Los ángulos del mejor tema (selector, fase 1): pares de palabras primero, luego palabras sueltas."""
    a = semillas()["angulos"]
    return [x["termino"] for x in a["bigramas"]] + [x["termino"] for x in a["unigramas"]]


# ---------- contadores de la ronda 2 ----------
def sumar_ronda(clave: str, n: int = 1) -> None:
    c = leer("contadores_corrida.json", {})
    c[clave] = c.get(clave, 0) + n
    guardar("contadores_corrida.json", c)


_contadas = {"total": 0, "uso": {}, "modelo": {}}


def sumar_gemini(gem: ThrottledGemini) -> None:
    """Suma al total las llamadas hechas por este proceso desde la última vez (por uso y por modelo)."""
    c = leer("contadores_corrida.json", {})
    nuevas = gem.calls - _contadas["total"]
    if nuevas:
        c["gemini_calls"] = c.get("gemini_calls", 0) + nuevas
        for clave, actual, ya in (("gemini_por_uso", gem.por_uso, _contadas["uso"]),
                                  ("gemini_por_modelo", gem.por_modelo, _contadas["modelo"])):
            d = c.setdefault(clave, {})
            for k, v in actual.items():
                delta = v - ya.get(k, 0)
                if delta:
                    d[k] = d.get(k, 0) + delta
        guardar("contadores_corrida.json", c)
        cum = leer("contadores.json", {})            # acumulado de toda la parte 2 (ronda 1 + ronda 2)
        cum["gemini_calls"] = cum.get("gemini_calls", 0) + nuevas
        guardar("contadores.json", cum)
    _contadas["total"] = gem.calls
    _contadas["uso"], _contadas["modelo"] = dict(gem.por_uso), dict(gem.por_modelo)


def llamadas_ronda(gem: ThrottledGemini) -> int:
    return leer("contadores_corrida.json", {}).get("gemini_calls", 0) + (gem.calls - _contadas["total"])


def version_guion() -> str:
    """Huella de lo que decide el guion: prompt del guionista, prompt del juez, perfil y ángulos. Si cambia, se rehacen todos."""
    import inspect
    src = (inspect.getsource(ScriptWriterAndres._prompt) + inspect.getsource(ScriptJudgeAndres.score)
           + (AQUI / "perfil_andres.json").read_text(encoding="utf-8")
           + "|".join(angulos_de_andres()))      # si la fase 1 cambia los ángulos, los guiones se rehacen
    return hashlib.sha1(src.encode("utf-8")).hexdigest()[:10]


def _parar_cuota(gem) -> None:
    log.error("CUOTA DIARIA DE GEMINI AGOTADA: paro limpio y dejo lo que hay.")
    K.marcar_cuota(ESTADO / "cuota_agotada.json", gem.agotados)   # con fecha: caduca al día siguiente
    sumar_gemini(gem)


def paralelo(fn, items, n=3):
    """Corre fn en hasta 3 hilos. Devuelve [(item, resultado | excepción)]."""
    def seguro(it):
        try:
            return it, fn(it)
        except Exception as e:  # noqa: BLE001
            return it, e
    with ThreadPoolExecutor(max_workers=n) as ex:
        return list(ex.map(seguro, items))


# ---------- corridas: en qué corrida entró cada cosa ----------
def estado_corridas() -> dict:
    c = leer("corridas.json", {})
    c.setdefault("actual", 1)
    for k in ("candidatos", "analisis", "guiones"):
        c.setdefault(k, {})
    return c


def ingreso(c: dict, tipo: str, vid: str) -> int:
    """Corrida en que entró (lo que no tiene marca viene de la corrida 1)."""
    return c[tipo].get(vid, 1)


# ---------- etapa 1: buscar (I): las búsquedas crecen solas ----------
def etiquetas_de(api, ids: list[str]) -> dict[str, list[str]]:
    """Tags + hashtags de YouTube (videos.list, 1 unidad de cuota por 50 videos)."""
    out = {}
    for i in range(0, len(ids), 50):
        for it in api.videos().list(part="snippet", id=",".join(ids[i:i + 50])).execute().get("items", []):
            out[it["id"]] = K.tags_de_snippet(it.get("snippet", {}))
    return out


def etapa_buscar(cfg: Config, args) -> None:
    """Etapa 1: busca Shorts nuevos en YouTube desde los ángulos y aplica el filtro viral."""
    from googleapiclient.discovery import build

    corr = estado_corridas()
    rondas = leer("rondas.json", [])
    corr["actual"] = max(r.get("ronda", 1) for r in rondas) + 1 if rondas else 1
    actual = corr["actual"]
    guardar("corridas.json", corr)
    guardar("contadores_corrida.json", {})        # los contadores de la corrida anterior ya quedaron en historial_corridas.json
    api = build("youtube", "v3", developerKey=cfg.youtube_api_key, cache_discovery=False)
    store = JsonStateStore(ESTADO / "estado_busqueda.json")     # el cursor de páginas de siempre
    cands = leer("candidatos.json", {})
    filtro = ThresholdViralFilter(args.min_views, args.min_likes)

    # tags de los Shorts virales que pasaron el nicho (por título): alimentan las búsquedas nuevas
    pre = leer("nicho_pre.json", {})
    etiquetas = leer("etiquetas.json", {})
    sin_tags = [v for v, j in pre.items() if j.get("adaptable") and v in cands and v not in etiquetas][:100]
    if sin_tags:
        etiquetas.update(etiquetas_de(api, sin_tags))
        guardar("etiquetas.json", etiquetas)
        sumar_ronda("youtube_otras_llamadas", (len(sin_tags) + 49) // 50)
    pasaron = {v: etiquetas[v] for v, j in pre.items() if j.get("adaptable") and v in etiquetas}

    # pool = búsquedas de los ángulos (semillas.json) y luego las de los tags; solo entran las que nunca se usaron
    usadas_lista = leer("queries_usadas.json", None)
    if usadas_lista is None:   # primera vez: las 15 de la corrida 1 cuentan como usadas
        usadas_lista = json.loads((AQUI / "queries.json").read_text(encoding="utf-8"))["queries"]
    usadas = {K.clave(q) for q in usadas_lista}
    import yaml
    plantillas = yaml.safe_load((AQUI.parent / "config.yaml").read_text(encoding="utf-8"))["angulos"]["plantillas_busqueda"]
    pool = (list(semillas()["busquedas_angulos"]) + K.combos_angulos(semillas()["angulos"], plantillas)
            + K.queries_de_tags(pasaron, canales={v: cands[v]["channel_title"] for v in pasaron}))
    plan = K.plan_busquedas(store._state, pool, usadas, args.busquedas, int(store.get_state("region_idx") or 0))
    log.info("plan de búsquedas (%d): %s", len(plan), [(r, q, "pág. siguiente" if t else "nueva") for r, q, t in plan])

    source = YouTubeSource(api, store, FixedQueryPlanner(["x"]), short_max_seconds=cfg.short_max_seconds)
    ids, errores, n_busq = [], 0, 0
    for region, q, token in plan:
        try:
            resp = source._search(q, token, region)
        except Exception as e:  # noqa: BLE001
            log.warning("búsqueda falló (%s, %r): %s", region, q, str(e)[:120])
            errores += 1
            continue
        n_busq += 1
        for it in resp.get("items", []):
            vid = it.get("id", {}).get("videoId")
            if vid and vid not in cands and vid not in ids:
                ids.append(vid)
        store.set_state(K.clave_pagina(region, q), resp.get("nextPageToken") or "")
        if token is None:
            usadas_lista.append(q)
    guardar("queries_usadas.json", usadas_lista)
    store.set_state("region_idx", str(int(store.get_state("region_idx") or 0) + sum(1 for _, _, t in plan if t is None)))

    nuevos = [c for c in source._hydrate(ids) if c.is_short(cfg.short_max_seconds)]
    for c in nuevos:
        cands[c.video_id] = asdict(c)
        corr["candidatos"][c.video_id] = actual
    guardar("candidatos.json", cands)
    guardar("corridas.json", corr)
    sumar_ronda("youtube_search_calls", n_busq)
    cum = leer("contadores.json", {})
    cum["youtube_search_calls"] = cum.get("youtube_search_calls", 0) + n_busq
    guardar("contadores.json", cum)
    virales_nuevos = [c.video_id for c in nuevos if filtro.passes(c)]
    log.info("corrida %d | search.list: %d (~%d unidades) | Shorts nuevos: %d (total %d) | virales nuevos: %d | errores: %d",
             actual, n_busq, n_busq * 100, len(nuevos), len(cands), len(virales_nuevos), errores)
    rondas.append({"cuando": datetime.now(timezone.utc).isoformat(timespec="seconds"), "ronda": actual,
                   "plan": [{"region": r, "query": q, "pagina_siguiente": bool(t)} for r, q, t in plan],
                   "search_calls": n_busq, "shorts_nuevos": len(nuevos), "virales_nuevos": len(virales_nuevos),
                   "errores": errores, "umbral_views": args.min_views, "umbral_likes": args.min_likes})
    guardar("rondas.json", rondas)
    guardar("queries_corrida.json", {"corrida": actual, "plan": rondas[-1]["plan"], "angulos": angulos_de_andres()})


# ---------- etapa 2: nicho (título) -> análisis -> nicho ----------
def prior(cands: list[Candidate]) -> list[Candidate]:
    """Orden previo al análisis, solo con números del video y el título (código)."""
    ms = [compute_metrics(c.views, c.likes, c.comment_count, c.published_at, c.channel_subs) for c in cands]
    pct = {k: ranking._percentiles([m[k] for m in ms]) for k in ("views_per_day", "like_rate", "x_canal")}
    pts = []
    for i, c in enumerate(cands):
        base = sum(pct[k][i] for k in pct) / 3
        pts.append((base + (0.3 if ranking.numero_en_gancho("", c.title) else 0.0), c))
    return [c for _, c in sorted(pts, key=lambda t: t[0], reverse=True)]


def etapa_analizar(cfg: Config, args, gem: ThrottledGemini, perfil: dict) -> None:
    """Etapa 2: juez de nicho por título y análisis con Gemini de los Shorts que pasan (tope por corrida)."""
    cands = {k: cand_de(v) for k, v in leer("candidatos.json", {}).items()}
    corr = estado_corridas()
    nuevos_ids = {v for v, n in corr["candidatos"].items() if n == corr["actual"]}
    filtro = ThresholdViralFilter(args.min_views, args.min_likes)
    virales = [c for c in cands.values() if filtro.passes(c)]
    juez = NicheJudgeAndres(gem, cfg.gemini_niche_model, perfil)

    # 2a) juez de nicho con el título, por lotes de 25 (solo texto), a los virales que aún no lo tienen
    pre = leer("nicho_pre.json", {})
    pend = [c for c in virales if c.video_id not in pre]
    log.info("corrida %d | virales: %d (nuevos: %d) | juez de nicho (título) a %d", corr["actual"], len(virales),
             sum(1 for c in virales if c.video_id in nuevos_ids), len(pend))
    try:
        with gem.uso("nicho_titulo"):
            pre.update(juez.juzgar_titulos(pend))
    except GeminiQuotaExhausted:
        guardar("nicho_pre.json", pre)
        _parar_cuota(gem)
        return
    except Exception as e:  # noqa: BLE001
        log.warning("juez de nicho por lotes falló: %s", str(e)[:160])
    guardar("nicho_pre.json", pre)

    # 2b) elegir hasta --max-analizar POR CORRIDA entre los virales que pasan el nicho y NO se analizaron antes
    #     (los Shorts en español primero, y dentro de cada idioma los de esta corrida; máx. 2 por canal)
    analisis = leer("analisis.json", {})
    ok = [c for c in virales if pre.get(c.video_id, {}).get("adaptable")]
    rendidos = {v for v, f in leer("fallos_analisis.json", {}).items() if isinstance(f, dict) and f["n"] >= 2}   # fallaron 2 veces: no se insiste
    a_analizar = K.elegir_para_analizar(ok, set(analisis) | rendidos, nuevos_ids, prior, args.max_analizar,
                                      preferir=lambda c: ranking.idioma_titulo(c.title) == "es")
    log.info("pasan nicho (título): %d | sin analizar: %d | a analizar ahora (tope %d por corrida): %d",
             len(ok), sum(1 for c in ok if c.video_id not in analisis), args.max_analizar, len(a_analizar))

    analizador = AnalizadorAndres(gem, cfg.gemini_video_model, perfil)

    def analizar(c):
        with gem.uso("analisis"):
            return analizador.analyze(c)

    quota = False
    for c, r in paralelo(analizar, a_analizar):
        if isinstance(r, GeminiQuotaExhausted):
            quota = True
        elif isinstance(r, Exception):
            log.warning("análisis falló en %s: %s", c.video_id, str(r)[:160])
            fallos = leer("fallos_analisis.json", {})
            previo = fallos.get(c.video_id)
            fallos[c.video_id] = {"n": (previo["n"] if isinstance(previo, dict) else 1 if previo else 0) + 1, "error": str(r)[:200]}
            guardar("fallos_analisis.json", fallos)
        else:
            analisis[c.video_id] = r.to_dict()
            corr["analisis"][c.video_id] = corr["actual"]
    guardar("analisis.json", analisis)
    guardar("corridas.json", corr)
    if quota:
        _parar_cuota(gem)

    # 2c) juez de nicho con el análisis, solo para los análisis que aún no lo tienen
    post = leer("nicho_post.json", {})
    pend = [cands[v] for v in analisis if v not in post]

    def juzgar_post(c):
        with gem.uso("nicho_post"):
            return juez.juzgar(c, analisis_de(analisis[c.video_id]))

    for c, r in paralelo(juzgar_post, pend):
        if isinstance(r, GeminiQuotaExhausted):
            _parar_cuota(gem)
        elif isinstance(r, Exception):
            log.warning("juez nicho falló en %s: %s", c.video_id, str(r)[:120])
        else:
            post[c.video_id] = r
    guardar("nicho_post.json", post)
    sumar_gemini(gem)
    log.info("analizados en total: %d | pasan nicho tras análisis: %d",
             len(analisis), sum(1 for v in post.values() if v["adaptable"]))


# ---------- ranking (código) ----------
def construir_items() -> list[dict]:
    """Junta candidatos, análisis, moldes, cercanía y guiones en la lista que usa el ranking."""
    cands = {k: cand_de(v) for k, v in leer("candidatos.json", {}).items()}
    analisis = leer("analisis.json", {})
    post = leer("nicho_post.json", {})
    cerc = leer("cercania.json", {}).get("items", {})
    corr = estado_corridas()
    items = []
    for vid, a in analisis.items():
        j = post.get(vid)
        if not j or not j["adaptable"]:
            continue
        c = cands[vid]
        m = compute_metrics(c.views, c.likes, c.comment_count, c.published_at, c.channel_subs)
        items.append({
            "video_id": vid, "metricas": m,
            "receta": ranking.encaje_receta(a, c.title, j["vende_producto"]),
            "cercania": cerc.get(vid, {}).get("cercania"),
            "cercania_top": cerc.get(vid, {}).get("top", []),
            "idioma": ranking.idioma_titulo(c.title),
            "corrida_ingreso": ingreso(corr, "analisis", vid),
        })
    return ranking.rank(items)


# ---------- etapa 3: moldes y términos prohibidos (E) ----------
def etapa_moldes(cfg: Config, args, gem: ThrottledGemini, perfil: dict) -> None:
    """Etapa 3: extrae el molde abstracto y los términos del mundo original (prohibidos en el guion)."""
    cands = {k: cand_de(v) for k, v in leer("candidatos.json", {}).items()}
    analisis = leer("analisis.json", {})
    moldes = leer("moldes.json", {})
    for vid in list(moldes):      # se vuelve a limpiar lo ya guardado (sin llamadas) por si el filtro de términos cambió
        moldes[vid]["terminos_prohibidos"] = limpiar_terminos(moldes[vid]["terminos_prohibidos"],
                                                              perfil["mundo_de_andres"]["palabras_permitidas"])
        if len(moldes[vid]["terminos_prohibidos"]) < 3:
            del moldes[vid]           # quedó con muy pocos términos: se extrae de nuevo
    guardar("moldes.json", moldes)
    ext = ExtractorMolde(gem, cfg.gemini_script_model, perfil)
    pend = [it["video_id"] for it in construir_items() if it["video_id"] not in moldes]
    log.info("moldes a extraer: %d", len(pend))

    def hacer(vid):
        with gem.uso("molde"):
            return ext.extraer(cands[vid], analisis_de(analisis[vid]))

    for vid, r in paralelo(hacer, pend):
        if isinstance(r, GeminiQuotaExhausted):
            _parar_cuota(gem)
        elif isinstance(r, Exception):
            log.warning("molde falló en %s: %s", vid, str(r)[:160])
        else:
            moldes[vid] = r
            log.info("molde %s: términos prohibidos: %s", vid, ", ".join(r["terminos_prohibidos"]))
    guardar("moldes.json", moldes)
    sumar_gemini(gem)


# ---------- etapa 4: cercanía a Andrés (H) ----------
def textos_referencia() -> list[dict]:
    return [{"id": r["id"], "texto": " ".join([r["titulo"], r.get("quotable") or "", " ".join(r.get("insights") or [])]).strip()}
            for r in semillas()["referencias_cercania"]]


def etapa_cercania(cfg: Config, args, gem: ThrottledGemini) -> None:
    """Etapa 4: mide con embeddings qué tan cerca está cada Short de los mejores videos de Andrés."""
    cands = leer("candidatos.json", {})
    analisis = leer("analisis.json", {})
    refs = textos_referencia()
    firma = hashlib.sha1(json.dumps(refs, ensure_ascii=False).encode("utf-8")).hexdigest()[:12]
    cache = leer("cercania.json", {})
    if cache.get("firma") != firma:
        cache = {"firma": firma, "modelo": cfg.gemini_embed_model, "referencias": [r["id"] for r in refs], "items": {}}
    pend = [v for v in analisis if v not in cache["items"]]
    if not pend:
        log.info("cercanía al día (%d)", len(cache["items"]))
        return
    textos = [r["texto"] for r in refs] + [
        " ".join([cands[v]["title"], analisis[v]["summary"], analisis[v]["hook"]]) for v in pend]
    with gem.uso("embeddings"):
        vecs = gem.embed_lote(textos)
    ref_v, cand_v = vecs[:len(refs)], vecs[len(refs):]
    for v, vec in zip(pend, cand_v):
        cos = sorted(((ranking.coseno(vec, r), refs[i]["id"]) for i, r in enumerate(ref_v)), reverse=True)
        cache["items"][v] = {"cercania": round(ranking.cercania(vec, ref_v), 4), "top": [i for _, i in cos[:3]]}
    guardar("cercania.json", cache)
    sumar_gemini(gem)
    log.info("cercanía calculada para %d videos con %d referencias", len(pend), len(refs))


# ---------- etapa 5: guiones que transponen (D, F, G) ----------
def etapa_guiones(cfg: Config, args, gem: ThrottledGemini, perfil: dict) -> None:
    """Etapa 5: escribe y juzga los guiones que faltan, con bloqueos y topes puestos por código."""
    cands = {k: cand_de(v) for k, v in leer("candidatos.json", {}).items()}
    analisis = leer("analisis.json", {})
    moldes = leer("moldes.json", {})
    guiones = leer("guiones.json", {})
    # 4) solo se escriben los que faltan; se rehacen todos únicamente si cambió el prompt del guionista/juez o el perfil
    version = version_guion()
    viejos = {v: g for v, g in guiones.items() if g.get("version") != version}
    if viejos:
        sin_version = {v: g for v, g in viejos.items() if "es_traduccion" not in g}   # los de la ronda 1 (traducían)
        if sin_version:
            guardar("guiones_v1.json", {**leer("guiones_v1.json", {}), **sin_version})
        guardar("guiones_anteriores.json", {**leer("guiones_anteriores.json", {}), **{v: g for v, g in viejos.items() if v not in sin_version}})
        guiones = {v: g for v, g in guiones.items() if v not in viejos}
        log.info("el prompt cambió: %d guiones anteriores archivados, se rehacen", len(viejos))
    corr = estado_corridas()
    angulos = angulos_de_andres()
    writer = ScriptWriterAndres(gem, cfg.gemini_script_model, perfil)
    juez = ScriptJudgeAndres(gem, MODELO_JUEZ_PRINCIPAL, cfg.gemini_judge_model, perfil)
    orden = construir_items()
    pend = [it["video_id"] for it in orden if it["video_id"] not in guiones and it["video_id"] in moldes][: args.max_guiones]
    log.info("guiones a escribir: %d (en orden de ranking) | ángulos: %s", len(pend), ", ".join(angulos[:8]))

    def hacer(vid: str) -> dict:
        c, a, ext = cands[vid], analisis_de(analisis[vid]), moldes[vid]
        historial, feedback = [], ""
        for intento in range(1, MAX_INTENTOS + 1):
            if intento > 1 and llamadas_ronda(gem) >= args.tope_gemini:
                log.warning("tope de %d llamadas a Gemini: no reescribo %s", args.tope_gemini, vid)
                break
            with gem.uso("guion"):
                s, _problemas = writer.write(c, a, ext, angulos, feedback)
            extras = dict(writer.extras.get(vid, {}))
            with gem.uso("juez"):
                j = juez.score(c, a, s, ext, angulos, extras)
            limpio = not terminos_presentes(texto_del_guion(s, extras.get("que_se_conserva", "")), ext["terminos_prohibidos"])
            historial.append({"intento": intento, "script": s.to_dict(), "extras": extras, "sin_terminos_prohibidos": limpio, **j})
            log.info("guion %s intento %d: nota %s es_traduccion=%s limpio=%s juez=%s", vid, intento, j["nota"],
                     j["es_traduccion"], limpio, j["modelo"])
            if j["nota"] is None:
                break                                  # el juez no respondió: no hay con qué decidir reescribir
            if j["nota"] >= MIN_NOTA and not j["es_traduccion"] and limpio:
                break
            feedback = ("EL JUEZ DICE QUE ES UNA TRADUCCIÓN del original: cambia la escena entera al mundo de Andrés. "
                        if j["es_traduccion"] else "") + j["comentario"]
        validos = [h for h in historial if h["sin_terminos_prohibidos"]]      # invariante: nunca sale uno con términos
        resultado = {"terminos_prohibidos": ext["terminos_prohibidos"], "intentos": len(historial),
                     "notas_por_intento": [(h["intento"], h["nota"], h["es_traduccion"]) for h in historial],
                     "modelos_juez": sorted({h["modelo"] for h in historial if h["modelo"]}),
                     "fallbacks_juez": [h["fallback"] for h in historial if h["fallback"]]}
        if not validos:
            return {**resultado, "bloqueado": True, "script": None, "extras": {}, "nota": None, "es_traduccion": None,
                    "comentario": "Todos los intentos usaron palabras del mundo del original: el código bloqueó el guion.",
                    "modelo_juez": None, "reescrito": len(historial) > 1, "topes": []}
        mejor = max(validos, key=lambda h: (-1 if h["nota"] is None else h["nota"], not h["es_traduccion"], h["intento"]))
        return {**resultado, "bloqueado": False, "script": mejor["script"], "extras": mejor["extras"], "nota": mejor["nota"],
                "es_traduccion": mejor["es_traduccion"], "comentario": mejor["comentario"], "modelo_juez": mejor["modelo"],
                "reescrito": len(historial) > 1, "topes": mejor["topes"], "intento_elegido": mejor["intento"]}

    for vid, r in paralelo(hacer, pend):
        if isinstance(r, GeminiQuotaExhausted):
            _parar_cuota(gem)
        elif isinstance(r, Exception):
            log.warning("guion falló en %s: %s", vid, str(r)[:160])
        else:
            r["version"] = version
            guiones[vid] = r
            corr["guiones"][vid] = corr["actual"]
    guardar("guiones.json", guiones)
    guardar("corridas.json", corr)
    sumar_gemini(gem)


# ---------- etapa 6: informe ----------
def etapa_informe(cfg: Config, args) -> None:
    """Etapa 6: ranking en código y escritura de referentes_andres.json y .html (sin llamadas a APIs)."""
    import informe_fase2
    informe_fase2.generar(AQUI, ESTADO, SALIDA, args, construir_items(), angulos_de_andres())


def main() -> None:
    """Lee los argumentos y corre la etapa pedida (o todas, en orden). Cada etapa reanuda desde estado/."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--etapa", choices=["todo", "buscar", "analizar", "moldes", "cercania", "guiones", "informe"],
                    default="todo")
    ap.add_argument("--busquedas", type=int, default=10,
                    help="búsquedas de YouTube por corrida (100 unidades de cuota cada una); con 10 salen 2 por región Latam")
    ap.add_argument("--min-views", type=int, default=500_000)
    ap.add_argument("--min-likes", type=int, default=30_000)
    ap.add_argument("--max-analizar", type=int, default=MAX_ANALIZAR_DEF,
                    help="análisis como máximo POR CORRIDA (solo de videos no analizados antes)")
    ap.add_argument("--max-guiones", type=int, default=12)
    ap.add_argument("--tope-gemini", type=int, default=TOPE_GEMINI_DEF, help="llamadas a Gemini de esta ronda")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    for ruidoso in ("googleapiclient", "httpx", "google_genai", "urllib3"):
        logging.getLogger(ruidoso).setLevel(logging.WARNING)

    cfg = Config.from_env()
    cfg_y_clientes(cfg)
    perfil = json.loads((AQUI / "perfil_andres.json").read_text(encoding="utf-8"))
    etapas = ["buscar", "analizar", "moldes", "cercania", "guiones", "informe"] if args.etapa == "todo" else [args.etapa]

    gem = None
    if any(e in etapas for e in ("analizar", "moldes", "cercania", "guiones")):
        gem = ThrottledGemini(cfg.gemini_api_key)
    for e in etapas:
        if e in ("analizar", "moldes", "cercania", "guiones") and K.cuota_vigente(ESTADO / "cuota_agotada.json"):
            log.warning("etapa %s omitida: la cuota diaria de Gemini se agotó hoy (%s). El aviso caduca mañana.", e, K.hoy_cuota())
            continue
        if e == "buscar":
            etapa_buscar(cfg, args)
        elif e == "analizar":
            etapa_analizar(cfg, args, gem, perfil)
        elif e == "moldes":
            etapa_moldes(cfg, args, gem, perfil)
        elif e == "cercania":
            etapa_cercania(cfg, args, gem)
        elif e == "guiones":
            etapa_guiones(cfg, args, gem, perfil)
        elif e == "informe":
            etapa_informe(cfg, args)


if __name__ == "__main__":
    main()
