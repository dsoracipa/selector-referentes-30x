"""Arma referentes_andres.json y referentes_andres.html (autocontenido, sin CDN, modo oscuro).

Todas las cifras salen de los archivos de estado (YouTube, embeddings y conteos de código). El texto de
"por qué se recomienda" lo arma el código con esos números, no un modelo.
"""
from __future__ import annotations

import html
import json
from datetime import datetime, timezone
from pathlib import Path

import ranking
from app.metrics import compute_metrics
from app.viral_filter import ThresholdViralFilter

E = html.escape
MIN_NOTA_RECOMENDADO = 7


def _leer(estado: Path, nombre: str, defecto):
    p = estado / nombre
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else defecto


def fmt_n(n) -> str:
    return "—" if n is None else f"{int(n):,}".replace(",", ".")


def fmt_f(x, d=1, suf="") -> str:
    return "—" if x is None else f"{x:.{d}f}".replace(".", ",") + suf


def guion_aprobado(g: dict | None) -> bool:
    """Un guion se puede recomendar si existe, no fue bloqueado, no es traducción y la nota llega a 7."""
    return bool(g and not g.get("bloqueado") and g.get("script") and not g.get("es_traduccion")
                and g.get("nota") is not None and g["nota"] >= MIN_NOTA_RECOMENDADO)


def _por_que_recomendado(it: dict, n: int, titulos_ref: dict) -> str:
    m, r = it["metricas"], it["receta"]
    cumple = [ranking.RECETA_LABELS[k] for k, v in r.items() if v]
    falta = [ranking.RECETA_LABELS[k] for k, v in r.items() if not v]
    g = it["guion"]
    t = (f"Puntaje {fmt_f(it['puntaje'], 2)} de 1: {fmt_n(round(m['views_per_day']))} vistas por día, "
         f"{fmt_f((m['like_rate'] or 0) * 100, 1, ' %')} de likes por vista y "
         f"{fmt_f(m['x_canal'], 1, ' x')} las vistas sobre los suscriptores del canal. ")
    if it.get("cercania") is not None:
        cerca = ", ".join(f"«{titulos_ref.get(i, i)[:50]}»" for i in it.get("cercania_top", [])[:2])
        t += (f"Cercanía a Andrés (coseno medio con sus 3 videos más parecidos del tema): {fmt_f(it['cercania'], 3)}, "
              f"percentil {fmt_f((it['puntaje_cercania'] or 0) * 100, 0)} entre los referentes; los más parecidos: {cerca}. ")
    t += f"Cumple {len(cumple)} de 5 puntos de la receta de Andrés: {', '.join(cumple) or 'ninguno'}."
    if falta:
        t += f" No cumple: {', '.join(falta)}."
    t += (f" Su guion sacó {g['nota']} de 10 (juez {g.get('modelo_juez')}), es_traduccion = "
          f"{'sí' if g.get('es_traduccion') else 'no'}, y no usa ninguna de las {len(g.get('terminos_prohibidos', []))} "
          f"palabras del mundo del original.")
    return t + f" Es el primero con guion aprobado entre {n} referentes que pasaron todos los filtros."


def construir(aqui: Path, estado: Path, args, orden: list, angulos: list[str]) -> dict:
    cands = _leer(estado, "candidatos.json", {})
    analisis = _leer(estado, "analisis.json", {})
    pre = _leer(estado, "nicho_pre.json", {})
    post = _leer(estado, "nicho_post.json", {})
    guiones = _leer(estado, "guiones.json", {})
    guiones_v1 = _leer(estado, "guiones_v1.json", {})
    moldes = _leer(estado, "moldes.json", {})
    cerc = _leer(estado, "cercania.json", {})
    cont1 = _leer(estado, "contadores.json", {})
    cont2 = _leer(estado, "contadores_corrida.json", {})
    rondas = _leer(estado, "rondas.json", [])
    fallos = _leer(estado, "fallos_analisis.json", {})
    corr = _leer(estado, "corridas.json", {})
    actual = corr.get("actual", 1)
    nuevos = {v for v, n in corr.get("candidatos", {}).items() if n == actual}
    q_1 = json.loads((aqui / "queries.json").read_text(encoding="utf-8"))["queries"]
    sem = json.loads((aqui.parent / "salida" / "semillas.json").read_text(encoding="utf-8"))["temas"][0]
    titulos_ref = {r["id"]: r["titulo"] for r in sem["referencias_cercania"]}

    filtro = ThresholdViralFilter(args.min_views, args.min_likes)
    from app.models import Candidate
    virales = [v for v, d in cands.items() if filtro.passes(Candidate(**d))]
    virales_nuevos = [v for v in virales if v in nuevos]
    items = []
    for it in orden:
        vid = it["video_id"]
        c, a = cands[vid], analisis[vid]
        g = guiones.get(vid)
        mo = moldes.get(vid, {})
        v1 = guiones_v1.get(vid)
        items.append({
            "posicion": it["posicion"], "recomendado": False,
            "video_id": vid, "url": f"https://www.youtube.com/watch?v={vid}",
            "miniatura": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
            "titulo": c["title"], "canal": c["channel_title"], "publicado": c["published_at"],
            "duracion_seg": c["duration_seconds"], "vistas": c["views"], "likes": c["likes"],
            "comentarios": c["comment_count"], "suscriptores": c["channel_subs"],
            "idioma": it.get("idioma"), "corrida_ingreso": it.get("corrida_ingreso", 1),
            "nuevo_en_esta_corrida": it.get("corrida_ingreso", 1) == actual,
            "corrida_del_guion": corr.get("guiones", {}).get(vid, 1) if g else None,
            "metricas": it["metricas"], "receta": it["receta"],
            "puntaje": it["puntaje"], "puntaje_metricas": it["puntaje_metricas"],
            "puntaje_receta": it["puntaje_receta"], "puntaje_cercania": it.get("puntaje_cercania"),
            "cercania": it.get("cercania"), "cercania_top": it.get("cercania_top", []),
            "nicho_razon": post[vid]["razon"], "vende_producto": post[vid]["vende_producto"],
            "analisis": a, "molde": mo.get("molde"), "terminos_prohibidos": mo.get("terminos_prohibidos", []),
            "guion": ({"script": g["script"], "nota": g["nota"], "comentario_juez": g["comentario"],
                       "es_traduccion": g["es_traduccion"], "bloqueado": g["bloqueado"], "intentos": g["intentos"],
                       "notas_por_intento": g["notas_por_intento"], "modelo_juez": g.get("modelo_juez"),
                       "modelos_juez": g.get("modelos_juez", []), "fallbacks_juez": g.get("fallbacks_juez", []),
                       "topes": g.get("topes", []), "reescrito": g["reescrito"],
                       "terminos_prohibidos": g["terminos_prohibidos"],
                       "que_se_conserva": g["extras"].get("que_se_conserva", ""),
                       "a_confirmar_por_andres": [x for x in g["extras"].get("a_confirmar_por_andres", [])
                                                  if x.strip() and not x.strip().lower().startswith("ningun")]}
                      if g else None),
            "guion_v1": ({"nota": v1.get("nota"), "hook": v1["script"]["hook"]} if v1 else None),
        })
    # recomendado = el primero del ranking con guion aprobado (nota >= 7, no es traducción, sin términos prohibidos)
    for it in items:
        if guion_aprobado(it["guion"]):
            it["recomendado"] = True
            it["por_que_recomendado"] = _por_que_recomendado(it, len(items), titulos_ref)
            break
    # el mejor NUEVO de esta corrida (puede no ser el recomendado general): con guion aprobado si hay, si no el primero nuevo
    nuevos_items = [it for it in items if it["nuevo_en_esta_corrida"]]
    mejor_nuevo = next((it for it in nuevos_items if guion_aprobado(it["guion"])), nuevos_items[0] if nuevos_items else None)
    if mejor_nuevo:
        mejor_nuevo["mejor_nuevo"] = True
    descartados = []
    for vid, j in post.items():
        if not j["adaptable"]:
            descartados.append({"video_id": vid, "titulo": cands[vid]["title"], "etapa": "juez de nicho con análisis",
                                "razon": j["razon"]})
    for vid, j in pre.items():
        if not j["adaptable"] and vid in cands:
            descartados.append({"video_id": vid, "titulo": cands[vid]["title"], "etapa": "juez de nicho por título",
                                "razon": j["razon"]})
    bajo = any(r["umbral_views"] < 500_000 or r["umbral_likes"] < 30_000 for r in rondas)
    nuevos_en = [v for v in virales_nuevos if ranking.idioma_titulo(cands[v]["title"]) == "es"]
    ronda2 = next((r for r in reversed(rondas) if r.get("ronda") == actual), {})
    busqueda = {
        "queries_ronda1": q_1, "angulos": angulos,
        "umbral_views": args.min_views, "umbral_likes": args.min_likes, "bajaron_umbrales": bool(bajo),
        "short_max_seconds": 180,
        "rondas": rondas,
        "conteos": {
            "candidatos_shorts": len(cands), "virales": len(virales),
            "nicho_por_titulo": sum(1 for v in pre.values() if v["adaptable"]),
            "analizados_con_gemini": len(analisis), "nicho_tras_analisis": len(items),
            "con_guion": sum(1 for it in items if it["guion"] and not it["guion"]["bloqueado"]),
            "guion_aprobado": sum(1 for it in items if guion_aprobado(it["guion"])),
        },
        "corrida_actual": {
            "numero": actual, "search_calls": ronda2.get("search_calls", 0), "shorts_nuevos": len(nuevos),
            "virales_nuevos": len(virales_nuevos), "virales_nuevos_en_espanol": len(nuevos_en),
            "nicho_titulo_nuevos": sum(1 for v in virales_nuevos if pre.get(v, {}).get("adaptable")),
            "analizados_esta_corrida": sum(1 for v in analisis if corr.get("analisis", {}).get(v, 1) == actual),
            "analizados_de_shorts_nuevos": sum(1 for v in analisis if v in nuevos),
            "nicho_post_esta_corrida": sum(1 for v in analisis if corr.get("analisis", {}).get(v, 1) == actual
                                           and post.get(v, {}).get("adaptable")),
            "guiones_nuevos": sum(1 for v, n in corr.get("guiones", {}).items() if n == actual and v in guiones),
            "guiones_nuevos_aprobados": sum(1 for v, n in corr.get("guiones", {}).items()
                                            if n == actual and guion_aprobado(guiones.get(v))),
            "gemini_calls": cont2.get("gemini_calls", 0), "gemini_por_uso": cont2.get("gemini_por_uso", {}),
            "gemini_por_modelo": cont2.get("gemini_por_modelo", {}),
            "youtube_search_calls": cont2.get("youtube_search_calls", 0),
            "plan": ronda2.get("plan", []),
            "referentes_en_espanol_en_el_ranking": sum(1 for it in items if it["idioma"] == "es"),
        },
        "youtube_search_calls": cont1.get("youtube_search_calls", 0),
        "youtube_unidades_search_estimadas": cont1.get("youtube_search_calls", 0) * 100,
        "gemini_calls": cont1.get("gemini_calls", 0),
        "analisis_fallidos": fallos,
        "cuota_gemini_agotada": (estado / "cuota_agotada.json").exists(),
        "cercania": {"modelo": cerc.get("modelo"), "referencias": len(cerc.get("referencias", []))},
    }
    rec = next((it["video_id"] for it in items if it["recomendado"]), None)
    hist = _leer(estado, "historial_corridas.json", {})
    r1 = next((r for r in rondas if r.get("ronda", 1) == 1), None)
    if "1" not in hist and r1 and actual > 1:      # la corrida 1 (antes de los cambios) se reconstruye de lo que quedó
        hist["1"] = {"corrida": 1, "generado": r1["cuando"], "search_calls": r1["search_calls"],
                     "shorts_nuevos": r1["shorts_nuevos"], "virales_nuevos": sum(1 for v in virales if corr.get("candidatos", {}).get(v, 1) == 1),
                     "analizados_esta_corrida": sum(1 for v in analisis if corr.get("analisis", {}).get(v, 1) == 1),
                     "guiones_nuevos": len(guiones_v1), "guiones_nuevos_aprobados": None, "gemini_calls": None,
                     "nota": "corrida original, antes de transponer; los guiones de entonces traducían"}
    hist[str(actual)] = {"corrida": actual, "generado": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                         **{k: v for k, v in busqueda["corrida_actual"].items() if k != "plan"},
                         "recomendado": rec, "mejor_nuevo": mejor_nuevo["video_id"] if mejor_nuevo else None}
    (estado / "historial_corridas.json").write_text(json.dumps(hist, ensure_ascii=False, indent=1), encoding="utf-8")
    return {
        "generado": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "para": "@andresbilbao (uso interno de 30X)",
        "tema": "comunicación-y-persuasión",
        "busqueda": busqueda,
        "recomendado": rec,
        "mejor_nuevo": mejor_nuevo["video_id"] if mejor_nuevo else None,
        "corrida": actual,
        "referentes": items,
        "descartados": descartados,
        "limites": LIMITES,
    }


LIMITES = [
    "Las vistas, likes y suscriptores son los que YouTube devolvió el día de la corrida; cambian.",
    "Solo se buscó en YouTube Shorts (duración hasta 180 s). El filtro de nicho, el análisis, la extracción de palabras "
    "del mundo original y el juez de guion los hace Gemini; pueden fallar. El filtro viral, las métricas, la cercanía, "
    "el bloqueo por palabras prohibidas y el ranking son código.",
    "La lista de palabras prohibidas de cada original la propone Gemini (5 a 10 términos en español). Si se le escapa una "
    "palabra del mundo original, el código no la ve; por eso el juez también recibe la transcripción y dice es_traduccion.",
    "El juez usa gemini-3.8-flash mientras haya cuota gratis del día y vuelve a gemini-3.5-flash-lite si se agota; la "
    "nota de cada guion dice qué modelo la puso. Con es_traduccion = sí o con una palabra prohibida, el código topa la "
    "nota (4 y 3).",
    "Se analizó un número chico de Shorts (cuota gratis de Gemini); un viral bueno que no entró pudo quedar fuera. "
    "La selección previa usa el título, un orden por código y un juez de texto: un título engañoso puede hacer perder "
    "un buen referente.",
    "Los ángulos de Andrés salen del cálculo sobre 450 videos y un tema con 41; con tan pocos videos los términos "
    "son indicios, no leyes.",
    "Los 8 análisis de la ronda 1 se hicieron con el vocabulario de rasgos de gimnasio (campos 'tema' y 'zona_corporal' "
    "no aplican y no se usan); los de la ronda 2 usan el vocabulario del vault de Andrés.",
    "Los guiones son borradores. Nada de lo que dicen sobre la experiencia de Andrés está confirmado: revisa "
    "'a confirmar por Andrés' antes de grabar. No predicen vistas.",
    "El puntaje del ranking mezcla métricas de YouTube, encaje con la receta y cercanía por embeddings. La receta sale de "
    "posts de Andrés en Instagram, no de YouTube.",
    "Nada se subió a internet ni se guardó en Supabase; los datos de Andrés son de uso interno.",
]


# ------------------------------------------------------------------ HTML
CSS = """
:root{--bg:#0f1115;--card:#171a21;--card2:#1e222b;--tx:#e8eaf0;--mut:#9aa3b5;--ac:#6ea8ff;--ok:#5fd38d;--warn:#f2c14e;--bad:#ff7b7b;--bd:#2a2f3a}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--tx);font:16px/1.55 system-ui,Segoe UI,Roboto,sans-serif}
.wrap{max-width:1180px;margin:0 auto;padding:16px}
h1{font-size:1.6rem;margin:.2em 0}h2{font-size:1.25rem;margin:1.6em 0 .5em;border-bottom:1px solid var(--bd);padding-bottom:.3em}h3{font-size:1.05rem;margin:1em 0 .3em}
a{color:var(--ac)}small,.mut{color:var(--mut)}
.card{background:var(--card);border:1px solid var(--bd);border-radius:12px;padding:14px;margin:12px 0}
.rec{border-color:var(--ok);box-shadow:0 0 0 1px var(--ok) inset}
.badge{display:inline-block;padding:2px 10px;border-radius:99px;font-size:.8rem;background:var(--card2);border:1px solid var(--bd);margin:0 6px 4px 0}
.badge.ok{background:#16382a;border-color:var(--ok);color:var(--ok)}.badge.warn{background:#3a3016;border-color:var(--warn);color:var(--warn)}.badge.bad{background:#3a1a1a;border-color:var(--bad);color:var(--bad)}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:14px}@media(max-width:820px){.grid2{grid-template-columns:1fr}}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:8px;margin:8px 0}
.kpi{background:var(--card2);border-radius:8px;padding:8px 10px}.kpi b{display:block;font-size:1.15rem}.kpi span{font-size:.78rem;color:var(--mut)}
img.th{width:100%;max-width:360px;border-radius:8px;display:block;background:#000}
table{border-collapse:collapse;width:100%}th,td{border-bottom:1px solid var(--bd);padding:6px 8px;text-align:left;vertical-align:top;font-size:.92rem}th{color:var(--mut);font-weight:600}
.tablewrap{overflow-x:auto}
.beat{background:var(--card2);border-radius:8px;padding:8px 10px;margin:6px 0}.beat b{color:var(--ac)}
.say{color:var(--tx)}.see{color:var(--mut)}.scr{color:var(--warn)}
blockquote{margin:6px 0;padding:6px 12px;border-left:3px solid var(--ac);background:var(--card2);border-radius:0 8px 8px 0}
ul{padding-left:1.2em;margin:.3em 0}li{margin:.15em 0}
code{background:var(--card2);padding:1px 5px;border-radius:4px;word-break:break-word}
.rank{font-size:1.5rem;font-weight:700;color:var(--ok)}
"""


def _badge(txt, kind=""):
    return f'<span class="badge {kind}">{E(str(txt))}</span>'


def _kpis(it) -> str:
    m = it["metricas"]
    cel = [
        (fmt_n(it["vistas"]), "vistas"), (fmt_n(it["likes"]), "likes"),
        (fmt_f((m["like_rate"] or 0) * 100, 1, " %") if m["like_rate"] is not None else "—", "likes / vistas"),
        (fmt_n(round(m["views_per_day"])) if m["views_per_day"] is not None else "—", "vistas por día"),
        (fmt_n(it["suscriptores"]), "suscriptores"),
        (fmt_f(m["x_canal"], 1, " x") if m["x_canal"] is not None else "—", "x canal (vistas / subs)"),
    ]
    return '<div class="kpis">' + "".join(f'<div class="kpi"><b>{E(v)}</b><span>{E(k)}</span></div>' for v, k in cel) + "</div>"


def _formato_txt(f: dict) -> str:
    if not f:
        return "—"
    partes = [f.get("tipo_visual"), f.get("audio"), f"persona hablando: {'sí' if f.get('hay_persona_hablando') else 'no'}"
              if f.get("hay_persona_hablando") is not None else None, f.get("ritmo_cortes")]
    return " · ".join(str(p) for p in partes if p)


def _beats_original(a: dict) -> str:
    out = []
    for b in a.get("beats") or []:
        out.append(f'<div class="beat"><b>{E(str(b.get("timestamp", "")))}</b> '
                   f'<small>({E(str(b.get("duracion_seg", "")))} s)</small><br>'
                   f'<span class="see">Se ve:</span> {E(str(b.get("lo_que_se_ve", "")))}<br>'
                   f'<span class="say">Se oye:</span> {E(str(b.get("lo_que_se_oye", "")))}'
                   + (f'<br><span class="scr">En pantalla:</span> {E(str(b.get("texto_en_pantalla")))}'
                      if b.get("texto_en_pantalla") else "") + "</div>")
    return "".join(out) or "<p class='mut'>Sin beats.</p>"


def _guion_html(g: dict | None) -> str:
    if not g:
        return "<p class='mut'>Sin guion todavía (no alcanzó la cuota o el tope de la corrida; ver límites).</p>"
    if g.get("bloqueado") or not g.get("script"):
        return ("<p>" + _badge("BLOQUEADO por el código", "bad") + "</p><p>Todos los intentos usaron palabras del mundo del "
                f"original ({E(', '.join(g['terminos_prohibidos']))}). No se entrega guion para este referente.</p>")
    s = g["script"]
    nota = g["nota"]
    kind = "ok" if (nota is not None and nota >= 7 and not g.get("es_traduccion")) else "warn" if nota is not None else "bad"
    h = f'<p>{_badge("Nota del juez: " + (str(nota) + " / 10" if nota is not None else "sin nota"), kind)}'
    h += _badge("es_traduccion: " + ("SÍ" if g.get("es_traduccion") else "no"), "bad" if g.get("es_traduccion") else "ok")
    h += _badge(f"juez: {g.get('modelo_juez') or '—'}")
    if g["reescrito"]:
        h += _badge(f"{g['intentos']} intentos (notas: " + ", ".join(
            f"{n if n is not None else '—'}{'*' if t else ''}" for _, n, t in g["notas_por_intento"]) + ")", "warn")
    h += f'{_badge("≈ " + str(s.get("duracion_estimada_seg") or "?") + " s")}</p>'
    if g.get("topes"):
        h += f'<p class="mut">Topes del código: {E("; ".join(g["topes"]))}. (* = es_traduccion en ese intento)</p>'
    if g.get("fallbacks_juez"):
        h += f'<p class="mut">Juez de respaldo: {E("; ".join(sorted(set(g["fallbacks_juez"]))))}.</p>'
    h += f'<p><b>Gancho:</b></p><blockquote>{E(s["hook"])}</blockquote>'
    h += f'<p><b>Formato:</b> {E(_formato_txt(s.get("formato") or {}))}</p>'
    af = s.get("adaptacion_formato") or {}
    if af:
        h += (f'<p><b>Qué cambia respecto al original:</b> se mantiene: {E(str(af.get("se_mantiene", "")).rstrip(". "))}. '
              f'Cambia: {E(str(af.get("cambia", "")).rstrip(". "))}. Por qué: {E(str(af.get("por_que", "")))}</p>')
    if g.get("que_se_conserva"):
        h += f'<p><b>Qué conserva del original (el molde):</b> {E(g["que_se_conserva"])}</p>'
    for i, b in enumerate(s["desarrollo"], 1):
        h += (f'<div class="beat"><b>{i}. {E(str(b.get("beat", "")))}</b> <small>({E(str(b.get("duracion_seg", "")))} s)</small><br>'
              f'<span class="mut">Ángulo:</span> {E(str(b.get("angulo", "—")))} · <span class="mut">Situación:</span> '
              f'{E(str(b.get("situacion", "—")))}<br>'
              f'<span class="see">Se ve:</span> {E(str(b.get("lo_que_se_ve", "")) or "—")}<br>'
              f'<span class="say">Dice:</span> {E(str(b.get("lo_que_se_oye", "")))}'
              + (f'<br><span class="scr">En pantalla:</span> {E(str(b.get("texto_en_pantalla")))}'
                 if b.get("texto_en_pantalla") else "") + "</div>")
    h += f'<p><b>Cierre (CTA):</b> {E(s["cta"]) if s["cta"].strip() else "<span class=mut>sin CTA</span>"}</p>'
    if s.get("notas"):
        h += f'<p><b>Notas de producción:</b> {E(s["notas"])}</p>'
    if g.get("a_confirmar_por_andres"):
        h += "<p><b>A confirmar por Andrés:</b></p><ul>" + "".join(f"<li>{E(x)}</li>" for x in g["a_confirmar_por_andres"]) + "</ul>"
    if g.get("comentario_juez"):
        h += f'<p class="mut"><b>Comentario del juez:</b> {E(g["comentario_juez"])}</p>'
    h += (f'<p class="mut"><b>Palabras prohibidas del original (en español)</b>, ausentes en este guion: '
          f'{E(", ".join(g["terminos_prohibidos"]))}.</p>')
    return h


def _ref_html(it: dict) -> str:
    a = it["analisis"]
    r = it["receta"]
    rec = it["recomendado"]
    h = f'<div class="card{" rec" if rec else ""}">'
    h += f'<div><span class="rank">#{it["posicion"]}</span> '
    if rec:
        h += _badge("RECOMENDADO", "ok")
    if it.get("mejor_nuevo"):
        h += _badge("MEJOR NUEVO DE ESTA CORRIDA", "ok")
    h += _badge(f"entró en la corrida {it['corrida_ingreso']}", "warn" if it["nuevo_en_esta_corrida"] else "")
    if it["nuevo_en_esta_corrida"]:
        h += _badge("nuevo en esta corrida", "ok")
    h += _badge(f"puntaje {fmt_f(it['puntaje'], 2)}")
    h += _badge(f"métricas {fmt_f(it['puntaje_metricas'], 2)}") + _badge(f"receta {fmt_f(it['puntaje_receta'], 2)}")
    if it.get("puntaje_cercania") is not None:
        h += _badge(f"cercanía a Andrés {fmt_f(it['puntaje_cercania'], 2)} (coseno {fmt_f(it['cercania'], 3)})")
    h += _badge("idioma: " + str(it.get("idioma"))) + "</div>"
    h += f'<h3><a href="{E(it["url"])}" target="_blank" rel="noopener">{E(it["titulo"])}</a></h3>'
    h += f'<p class="mut">{E(it["canal"])} · {E(str(it["duracion_seg"]))} s · publicado {E((it["publicado"] or "")[:10])}</p>'
    if rec and it.get("por_que_recomendado"):
        h += f'<p><b>Por qué es el recomendado:</b> {E(it["por_que_recomendado"])}</p>'
    h += '<div class="grid2"><div>'
    h += f'<a href="{E(it["url"])}" target="_blank" rel="noopener"><img class="th" loading="lazy" src="{E(it["miniatura"])}" alt="Miniatura de {E(it["titulo"])}"></a>'
    h += _kpis(it)
    h += f'<h3>Referente original</h3><p><b>Formato:</b> {E(_formato_txt(a.get("formato") or {}))}</p>'
    d = (a.get("formato") or {}).get("descripcion")
    if d:
        h += f'<p>{E(d)}</p>'
    h += f'<p><b>Gancho:</b></p><blockquote>{E(a.get("hook", ""))}</blockquote>'
    h += f'<p><b>De qué trata:</b> {E(a.get("summary", ""))}</p>'
    rs = a.get("rasgos") or {}
    claves = ("hook_tipo", "estructura", "tono", "cta_tipo", "enfoque", "audiencia") if "hook_tipo" in rs else \
        ("tipo_gancho", "estructura", "tono", "tipo_cta")
    h += "<p>" + "".join(_badge(f"{k}: {rs[k]}") for k in claves if rs.get(k)) + "</p>"
    h += "<p><b>Por qué funcionó:</b></p><ul>" + "".join(f"<li>{E(str(x))}</li>" for x in a.get("why_it_worked") or []) + "</ul>"
    if it.get("molde"):
        m = it["molde"]
        h += (f'<p><b>Molde que se conserva:</b> {E(str(m.get("tipo_de_gancho", "")))}; gancho: {E(str(m.get("forma_del_gancho", "")))}; '
              f'estructura: {E(str(m.get("estructura", "")))}; {E(str(m.get("n_puntos", "?")))} puntos.</p>')
    h += "<p><b>Encaje con la receta de Andrés:</b></p><p>" + "".join(
        _badge(("✓ " if v else "✗ ") + ranking.RECETA_LABELS[k], "ok" if v else "") for k, v in r.items()) + "</p>"
    h += f'<p class="mut">Juez de nicho: {E(it["nicho_razon"])}</p>'
    h += f'<details><summary>Beats del original</summary>{_beats_original(a)}</details>'
    h += '</div><div>'
    h += "<h3>Guion transpuesto al mundo de Andrés</h3>" + _guion_html(it["guion"])
    if it.get("guion_v1"):
        h += (f'<p class="mut">Versión anterior (ronda 1, traducía): nota {it["guion_v1"]["nota"]}; gancho «'
              f'{E(it["guion_v1"]["hook"])}».</p>')
    h += "</div></div></div>"
    return h


def _tabla_otros(refs: list[dict]) -> str:
    return ("<div class='card tablewrap'><table><tr><th>#</th><th>Video</th><th>Canal</th><th>Corrida</th><th>Vistas</th>"
            "<th>x canal</th><th>Cercanía</th><th>Receta</th><th>Nota guion</th><th>es_traducción</th></tr>" + "".join(
                f'<tr><td>{it["posicion"]}</td><td><a href="{E(it["url"])}" target="_blank" rel="noopener">{E(it["titulo"][:60])}</a></td>'
                f'<td>{E(it["canal"])}</td><td>{it["corrida_ingreso"]}{" (nuevo)" if it["nuevo_en_esta_corrida"] else ""}</td>'
                f'<td>{fmt_n(it["vistas"])}</td>'
                f'<td>{fmt_f(it["metricas"]["x_canal"], 1, " x")}</td><td>{fmt_f(it.get("cercania"), 3)}</td>'
                f'<td>{sum(1 for v in it["receta"].values() if v)}/5</td>'
                f'<td>{(str(it["guion"]["nota"]) if it["guion"] and it["guion"]["nota"] is not None else "—")}</td>'
                f'<td>{("sí" if it["guion"]["es_traduccion"] else "no") if it["guion"] and it["guion"]["es_traduccion"] is not None else "—"}</td></tr>'
                for it in refs) + "</table></div>")


def html_doc(d: dict) -> str:
    b = d["busqueda"]
    c = b["conteos"]
    k = b["corrida_actual"]
    refs = d["referentes"]
    h = ['<!doctype html><html lang="es"><head><meta charset="utf-8">'
         '<meta name="viewport" content="width=device-width,initial-scale=1">'
         f'<title>Referentes de comunicación para Andrés Bilbao</title><style>{CSS}</style></head><body><div class="wrap">']
    h.append("<h1>Referentes de comunicación y persuasión para @andresbilbao</h1>")
    h.append(f'<p class="mut">YouTube Shorts virales encontrados con la máquina de referentes, con un guion transpuesto al mundo de '
             f'Andrés. Uso interno de 30X. Corrida {d["corrida"]}, generada {E(d["generado"][:16].replace("T", " "))} UTC.</p>')

    h.append(f"<h2>Esta corrida (n.º {k['numero']})</h2><div class='card'>")
    h.append("<div class='kpis'>" + "".join(
        f'<div class="kpi"><b>{E(fmt_n(v))}</b><span>{E(t)}</span></div>' for t, v in [
            ("búsquedas en YouTube", k["search_calls"]), ("Shorts nuevos", k["shorts_nuevos"]),
            ("virales nuevos", k["virales_nuevos"]), ("virales nuevos en español", k["virales_nuevos_en_espanol"]),
            ("pasan nicho (título), nuevos", k["nicho_titulo_nuevos"]), ("analizados en esta corrida", k["analizados_esta_corrida"]),
            ("pasan nicho tras análisis", k["nicho_post_esta_corrida"]), ("guiones nuevos", k["guiones_nuevos"]),
            ("guiones nuevos aprobados", k["guiones_nuevos_aprobados"]), ("llamadas a Gemini", k["gemini_calls"])]) + "</div>")
    if k["plan"]:
        h.append("<p><b>Búsquedas de esta corrida</b> (nuevas desde los ángulos y tags, o página siguiente de una anterior):</p><ul>" +
                 "".join(f"<li><code>{E(p['query'])}</code> · {E(str(p['region'] or 'sin región'))} · "
                         f"{'página siguiente' if p['pagina_siguiente'] else 'nueva'}</li>" for p in k["plan"]) + "</ul>")
    if k["gemini_por_uso"]:
        h.append("<p class='mut'>Llamadas a Gemini por uso: " + ", ".join(f"{E(u)} {n}" for u, n in k["gemini_por_uso"].items()) +
                 ". Por modelo: " + ", ".join(f"{E(u)} {n}" for u, n in k["gemini_por_modelo"].items()) + ".</p>")
    h.append("</div>")

    # cómo se buscó (acumulado)
    h.append("<h2>Cómo se buscó (acumulado)</h2><div class='card'>")
    h.append("<div class='kpis'>" + "".join(
        f'<div class="kpi"><b>{E(fmt_n(v))}</b><span>{E(t)}</span></div>' for t, v in [
            ("Shorts candidatos", c["candidatos_shorts"]), ("pasan filtro viral", c["virales"]),
            ("pasan nicho (título)", c["nicho_por_titulo"]), ("analizados con Gemini", c["analizados_con_gemini"]),
            ("pasan nicho tras análisis", c["nicho_tras_analisis"]), ("con guion", c["con_guion"]),
            ("guion aprobado", c["guion_aprobado"]),
            ("llamadas a Gemini (todas las corridas)", b["gemini_calls"]), ("búsquedas en YouTube (todas)", b["youtube_search_calls"])]) + "</div>")
    h.append(f'<p><b>Filtro viral (código):</b> al menos {fmt_n(b["umbral_views"])} vistas y {fmt_n(b["umbral_likes"])} likes, y '
             f'duración de {b["short_max_seconds"]} s o menos. '
             + ("<b>Se bajaron los umbrales.</b>" if b["bajaron_umbrales"] else "<b>No se bajaron los umbrales.</b>") + "</p>")
    h.append(f'<p><b>Ángulos de Andrés</b> (selector, fase 1): {E(", ".join(b["angulos"][:12]))}.</p>')
    h.append(f'<p class="mut">Cuota de YouTube gastada en búsquedas desde la corrida 1: '
             f'≈ {fmt_n(b["youtube_unidades_search_estimadas"])} unidades (límite diario 10.000). Cercanía: embeddings '
             f'{E(str(b["cercania"]["modelo"]))} contra {b["cercania"]["referencias"]} videos del tema de Andrés.</p>')
    if b["cuota_gemini_agotada"]:
        h.append("<p><span class='badge bad'>La cuota diaria de Gemini se agotó hoy: se entregó lo que alcanzó a hacerse.</span></p>")
    h.append("</div>")

    if refs:
        rec = next((it for it in refs if it["recomendado"]), None)
        nuevo = next((it for it in refs if it.get("mejor_nuevo")), None)
        if rec:
            h.append("<h2>Referente recomendado (el mejor de todos)</h2>")
            h.append(_ref_html(rec))
        else:
            h.append("<h2>Referente recomendado</h2><div class='card'><p>Ningún referente tiene un guion aprobado "
                     "(nota de 7 o más, es_traduccion = no, sin palabras prohibidas). Mira la tabla de abajo.</p></div>")
        if nuevo and nuevo is not rec:
            h.append("<h2>Mejor nuevo de esta corrida</h2>")
            h.append(_ref_html(nuevo))
        elif nuevo:
            h.append("<p class='mut'>El mejor nuevo de esta corrida es también el recomendado.</p>")
        elif k["numero"] > 1:
            h.append("<h2>Mejor nuevo de esta corrida</h2><div class='card'><p>Esta corrida no sumó ningún referente nuevo "
                     "que pasara todos los filtros.</p></div>")
        otros = [it for it in refs if it is not rec and it is not nuevo]
        if otros:
            h.append("<h2>Todos los referentes</h2>")
            h.append(_tabla_otros(refs))
            for it in otros:
                h.append(_ref_html(it))
    else:
        h.append("<div class='card'><p>Ningún video pasó todos los filtros.</p></div>")

    h.append("<h2>Cómo se ordenó</h2><div class='card'><p>Puntaje = 70 % de (50 % promedio de percentiles de vistas por día, "
             "likes por vista y x canal + 50 % encaje con la receta de 5 puntos: número en el gancho, lista o checklist, promesa o "
             "negación de mito, audiencia general con tono divulgativo, no vende y CTA seguir o ninguno) + 30 % percentil de la "
             "cercanía a Andrés (promedio de los 3 cosenos más altos entre el Short y los mejores videos de su tema). "
             "El recomendado es el primero del ranking cuyo guion tiene nota de 7 o más, es_traduccion = no y ninguna palabra "
             "prohibida. Todo se calcula en código.</p></div>")
    if d["descartados"]:
        h.append("<h2>Descartados por el juez de nicho</h2><div class='card tablewrap'><table><tr><th>Video</th><th>Etapa</th><th>Razón</th></tr>" +
                 "".join(f'<tr><td><a href="https://www.youtube.com/watch?v={E(x["video_id"])}" target="_blank" rel="noopener">{E(x["titulo"][:60])}</a></td>'
                         f'<td>{E(x["etapa"])}</td><td>{E(x["razon"])}</td></tr>' for x in d["descartados"][:60]) +
                 "</table>" + (f'<p class="mut">Mostrando 60 de {len(d["descartados"])}.</p>' if len(d["descartados"]) > 60 else "") + "</div>")
    h.append("<h2>Límites honestos</h2><div class='card'><ul>" + "".join(f"<li>{E(x)}</li>" for x in d["limites"]) + "</ul></div>")
    h.append("</div></body></html>")
    return "\n".join(h)


def generar(aqui: Path, estado: Path, salida: Path, args, orden: list, angulos: list[str]) -> None:
    d = construir(aqui, estado, args, orden, angulos)
    salida.mkdir(parents=True, exist_ok=True)
    (salida / "referentes_andres.json").write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    (salida / "referentes_andres.html").write_text(html_doc(d), encoding="utf-8")
