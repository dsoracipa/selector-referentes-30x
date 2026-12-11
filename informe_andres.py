"""Informe único para Andrés: salida\\andres.html (un archivo, sin CDN, claro/oscuro).

Junta las dos fases: qué tema trabajar y por qué (fase 1), sus mejores videos sin los que venden, la receta que
rinde, y los referentes de YouTube con su guion transpuesto (fase 2), con el historial de corridas.
Cada cifra sale de los archivos que escribe el cálculo (semillas.json, temas.csv, rasgos.csv, ranking.csv,
referentes_andres.json, historial_corridas.json); aquí no se calcula nada nuevo, solo se muestra.

Uso:  python informe_andres.py        (lo llama correr_todo.py al final)
"""
from __future__ import annotations

import json
import sys
from html import escape
from pathlib import Path

import pandas as pd

import rutas

CSS = """
:root{--bg:#fafaf7;--fg:#1d2330;--mut:#667085;--card:#fff;--line:#e4e7ec;--acc:#2f6fed;--ok:#12805c;--warn:#b54708;--bad:#b42318;--chip:#eef2ff}
@media (prefers-color-scheme:dark){:root{--bg:#12151c;--fg:#e6e9f0;--mut:#9aa4b5;--card:#1b1f29;--line:#2c3240;--acc:#7aa2ff;--ok:#4cd3a3;--warn:#f5a45a;--bad:#ff8a80;--chip:#262d44}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
main{max-width:1000px;margin:0 auto;padding:16px}h1{font-size:1.6rem;margin:.2em 0}
h2{font-size:1.25rem;margin:1.8em 0 .5em;border-bottom:1px solid var(--line);padding-bottom:.25em}h3{font-size:1.05rem;margin:1em 0 .3em}
a{color:var(--acc);word-break:break-word}p,li{max-width:75ch}.mut{color:var(--mut)}.small{font-size:.88rem}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}
.kpi{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px 12px}.kpi b{display:block;font-size:1.35rem}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px 14px;margin:10px 0}
.card.rec{border-color:var(--ok)}.callout{border-left:4px solid var(--acc);background:var(--card);padding:10px 14px;border-radius:0 10px 10px 0;margin:10px 0}
.callout.warn{border-color:var(--warn)}
.chip{display:inline-block;padding:1px 9px;border-radius:99px;background:var(--chip);font-size:.8rem;margin:0 4px 4px 0}
.chip.ok{color:var(--ok)}.chip.warn{color:var(--warn)}.chip.bad{color:var(--bad)}
.wrap{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:.88rem;background:var(--card)}
th,td{border-bottom:1px solid var(--line);padding:6px 8px;text-align:left;vertical-align:top}td.n,th.n{text-align:right;white-space:nowrap}
.beat{background:var(--chip);border-radius:8px;padding:6px 10px;margin:6px 0;font-size:.92rem}
blockquote{margin:6px 0;padding:6px 12px;border-left:3px solid var(--acc);background:var(--chip);border-radius:0 8px 8px 0}
code{background:var(--chip);padding:0 4px;border-radius:4px}
"""


def e(x) -> str:
    return escape(str(x), quote=True)


def num(x, d=1) -> str:
    if x is None or (isinstance(x, float) and pd.isna(x)):
        return "–"
    s = f"{x:,.{d}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def n0(x) -> str:
    return num(x, 0)


def link(url, txt) -> str:
    return f'<a href="{e(url)}" target="_blank" rel="noopener noreferrer">{e(txt)}</a>'


def chip(t, kind="") -> str:
    return f'<span class="chip {kind}">{e(t)}</span>'


def tabla(cab, filas, num_cols=()) -> str:
    th = "".join(f'<th class="{"n" if i in num_cols else ""}">{e(h)}</th>' for i, h in enumerate(cab))
    tr = "".join("<tr>" + "".join(f'<td class="{"n" if i in num_cols else ""}">{c}</td>' for i, c in enumerate(f)) + "</tr>"
                 for f in filas)
    return f'<div class="wrap"><table><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table></div>'


def _json(p: Path, defecto):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else defecto


# ---------------------------------------------------------------- secciones
def seccion_tema(sem: dict, temas: pd.DataFrame, n_ranking: int, n_vende: int) -> str:
    t1 = sem["temas"][0]
    t2 = sem["temas"][1] if len(sem["temas"]) > 1 else None
    m = sem["margen"]
    claro = m["lectura"] == "claro"
    fila = temas[temas["tema"] == t1["tema"]].iloc[0]
    h = (f'<div class="callout {"" if claro else "warn"}"><b>Trabajar primero: {e(t1["tema"])}</b> ({t1["n_videos"]} videos). '
         f'Índice {num(t1["indice"])}')
    if t2:
        h += (f' contra {num(t2["indice"])} del #2 ({e(t2["tema"])}, {t2["n_videos"]} videos): diferencia de '
              f'{num(m["diferencia_indice"])} puntos. Al remuestrear los videos de cada tema, el #1 le gana al #2 el '
              f'{num(m["probabilidad_1_gana_a_2"] * 100, 0)} % de las veces. <b>Margen: {e(m["lectura"])}.</b>')
        if not claro:
            h += (f' Es casi un empate: {e(t2["tema"])} también es una apuesta válida: '
                  f'con este margen la diferencia no es concluyente.')
    h += "</div>"
    h += (f'<p>Por qué: puntaje mediano <b>{num(t1["puntaje_mediano"])}</b>, <b>{num(t1["pct_top20"], 0)} %</b> de sus videos en el top 20 % '
          f'del catálogo y alcance ajustado mediano <b>{num(fila["alcance_ajustado_mediano"], 2)}x</b> la normalidad de la cuenta '
          f'(vistas ÷ mediana de vistas de la cuenta en ±30 días). El ranking tiene {n0(n_ranking)} videos; '
          f'{n0(n_vende)} venden y por eso no cuentan como modelo.</p>')
    return h


def seccion_mejores(sem: dict) -> str:
    t1 = sem["temas"][0]
    filas = [[i, link(v["permalink"], v["titulo"] or v["id"]), num(v["puntaje"]), e(v["etiqueta"] or "–"), n0(v["vistas"]),
              e(v["quotable"])] for i, v in enumerate(t1["mejores_videos"], 1)]
    return (f'<p>Los 5 mejores videos de «{e(t1["tema"])}» <b>sin los que venden</b> (se excluyeron '
            f'{t1["videos_que_venden_excluidos"]} del tema que mencionan un programa, piden «comenta X», aplican o llevan link de venta):</p>'
            + tabla(["", "Video", "Puntaje", "Etiqueta", "Vistas", "Frase clave"], filas, num_cols=(0, 2, 4)))


def seccion_receta(sem: dict, rasgos: pd.DataFrame) -> str:
    t1 = sem["temas"][0]
    dom = t1["dominantes"]
    nombres = {"hook_tipo": "Gancho", "formato": "Formato", "estructura": "Estructura"}
    h = ("<p>Lo que más se repite en la mitad de arriba del tema: " + "; ".join(
        f'<b>{nombres[k]}:</b> {e(v["valor"] or "–")} ({v["n"]} de {v["de"]}, {num(v["pct"], 0)} %)' for k, v in dom.items()) + ".</p>")

    def fila(x):
        return [e(x.rasgo), e(x.valor), n0(x.n_con), num(x.pct_en_top, 0) + " %", num(x.pct_en_resto, 0) + " %",
                num(x.lift, 1) + "x", num(x.puntaje_mediano_con), num(x.puntaje_mediano_sin),
                num(x.compartidos_mediano_con * 100, 2) + " %", num(x.compartidos_mediano_sin * 100, 2) + " %"]
    cab = ["Rasgo", "Valor", "Videos con él", "% del top", "% del resto", "Lift", "Puntaje med. con", "Puntaje med. sin",
           "Compartidos con", "Compartidos sin"]
    conf = rasgos[rasgos["confiable"]]
    partes = []
    for rasgo, titulo in (("numero_primera_frase", "Número en la primera frase"), ("cta_tipo", "Cierre (CTA)"),
                          ("vende", "Contenido que vende"), ("hook_tipo", "Tipo de gancho"), ("estructura", "Estructura")):
        sub = conf[conf["rasgo"] == rasgo].sort_values("lift", ascending=False)
        if rasgo in ("hook_tipo", "estructura"):
            sub = sub.head(3)
        if len(sub):
            partes.append(f"<h3>{e(titulo)}</h3>" + tabla(cab, [fila(x) for x in sub.itertuples()], num_cols=tuple(range(2, 10))))
    h += "".join(partes)
    h += ('<p class="small mut">Lift = qué parte del top 20 % tiene el rasgo ÷ qué parte del resto lo tiene. Se mide con el puntaje '
          'ajustado y los compartidos sobre alcance, no con vistas brutas. Solo se muestran rasgos con al menos 5 videos con y sin él.</p>')
    h += ("<p><b>Cierre de los guiones:</b> «guardá este video y seguinos» o sin CTA. Nunca «comenta X» ni vender un programa: "
          "en el dataset esos videos rinden menos (tabla «Contenido que vende» y «Cierre»), y el código y el juez lo revisan.</p>")
    return h


def _guion(g: dict | None) -> str:
    if not g:
        return '<p class="mut">Sin guion todavía.</p>'
    if g.get("bloqueado") or not g.get("script"):
        return f'<p>{chip("BLOQUEADO por el código", "bad")} Usó palabras del mundo del original; no se entrega.</p>'
    s = g["script"]
    ok = g["nota"] is not None and g["nota"] >= 7 and not g.get("es_traduccion")
    h = (f'<p>{chip(f"nota {g["nota"]} / 10" if g["nota"] is not None else "sin nota", "ok" if ok else "warn")}'
         f'{chip("es_traduccion: " + ("sí" if g.get("es_traduccion") else "no"), "bad" if g.get("es_traduccion") else "ok")}'
         f'{chip("juez: " + str(g.get("modelo_juez") or "–"))}{chip(str(g["intentos"]) + " intento(s)")}</p>')
    h += f'<blockquote>{e(s["hook"])}</blockquote>'
    for i, b in enumerate(s["desarrollo"], 1):
        h += (f'<div class="beat"><b>{i}. {e(b.get("beat", ""))}</b> · ángulo: {e(b.get("angulo", "–"))} · '
              f'{e(b.get("situacion", ""))}<br>{e(b.get("lo_que_se_oye", ""))}</div>')
    h += f'<p><b>Cierre:</b> {e(s["cta"]) if s["cta"].strip() else "sin CTA"}</p>'
    if g.get("a_confirmar_por_andres"):
        h += "<p class='small mut'>A confirmar por Andrés: " + e("; ".join(g["a_confirmar_por_andres"])) + "</p>"
    return h


def _ref(it: dict, etiqueta_extra: str = "") -> str:
    h = f'<div class="card{" rec" if it["recomendado"] else ""}"><div>'
    if it["recomendado"]:
        h += chip("RECOMENDADO", "ok")
    if it.get("mejor_nuevo"):
        h += chip("MEJOR NUEVO DE ESTA CORRIDA", "ok")
    if it["nuevo_en_esta_corrida"]:
        h += chip("nuevo en esta corrida", "ok")
    h += chip(f"entró en la corrida {it['corrida_ingreso']}") + chip(f"#{it['posicion']} · puntaje {num(it['puntaje'], 2)}")
    if it.get("cercania") is not None:
        h += chip(f"cercanía a Andrés {num(it['cercania'], 3)}")
    h += chip(f"idioma: {it.get('idioma')}") + "</div>"
    h += (f'<h3>{link(it["url"], it["titulo"])}</h3><p class="mut">{e(it["canal"])} · {n0(it["vistas"])} vistas · '
          f'{n0(it["likes"])} likes · {num(it["metricas"]["x_canal"], 1)}x sus suscriptores</p>')
    if it.get("por_que_recomendado"):
        h += f'<p><b>Por qué:</b> {e(it["por_que_recomendado"])}</p>'
    return h + _guion(it["guion"]) + "</div>"


def seccion_referentes(ref: dict) -> str:
    items = ref["referentes"]
    if not items:
        return "<p>Todavía no hay referentes.</p>"
    rec = next((i for i in items if i["recomendado"]), None)
    nuevo = next((i for i in items if i.get("mejor_nuevo")), None)
    h = ""
    if rec:
        h += "<h3>Recomendado (el mejor de todos)</h3>" + _ref(rec)
    else:
        h += "<p>Ningún referente tiene guion aprobado (nota 7 o más, es_traduccion = no).</p>"
    if nuevo and nuevo is not rec:
        h += "<h3>Mejor nuevo de esta corrida</h3>" + _ref(nuevo)
    elif nuevo:
        h += '<p class="mut">El mejor nuevo de esta corrida es también el recomendado.</p>'
    filas = [[i["posicion"], link(i["url"], i["titulo"][:60]), e(i["canal"]), f'{i["corrida_ingreso"]}{" (nuevo)" if i["nuevo_en_esta_corrida"] else ""}',
              n0(i["vistas"]), num(i.get("cercania"), 3),
              (str(i["guion"]["nota"]) if i["guion"] and i["guion"]["nota"] is not None else "–"),
              ("sí" if i["guion"]["es_traduccion"] else "no") if i["guion"] and i["guion"]["es_traduccion"] is not None else "–"]
             for i in items]
    h += "<h3>Todos los referentes</h3>" + tabla(["#", "Video", "Canal", "Corrida", "Vistas", "Cercanía", "Nota guion", "es_traducción"],
                                                 filas, num_cols=(0, 4, 5, 6))
    otros = [i for i in items if i is not rec and i is not nuevo]
    h += "<details><summary>Guiones de los demás referentes</summary>" + "".join(_ref(i) for i in otros) + "</details>"
    return h


def seccion_historial(hist: dict) -> str:
    filas = []
    for k in sorted(hist, key=int):
        x = hist[k]
        filas.append([k, e(str(x.get("generado", ""))[:16].replace("T", " ")), n0(x.get("search_calls")), n0(x.get("shorts_nuevos")),
                      n0(x.get("virales_nuevos")), n0(x.get("analizados_esta_corrida")), n0(x.get("guiones_nuevos")),
                      n0(x.get("guiones_nuevos_aprobados")), n0(x.get("gemini_calls")), e(x.get("nota", ""))])
    return tabla(["Corrida", "Fecha (UTC)", "Búsquedas YouTube", "Shorts nuevos", "Virales nuevos", "Analizados", "Guiones nuevos",
                  "Aprobados", "Llamadas Gemini", "Nota"], filas, num_cols=(0, 2, 3, 4, 5, 6, 7, 8))


def generar(r: dict | None = None) -> Path:
    r = r or rutas.cargar()
    sal = r["salida"]
    estado = rutas.RAIZ / "fase2" / "estado"
    sem = _json(sal / "semillas.json", None)
    if not sem:
        raise SystemExit("Falta salida\\semillas.json: corre primero la fase 1 (python selector.py).")
    temas = pd.read_csv(sal / "temas.csv")
    rasgos = pd.read_csv(sal / "rasgos.csv")
    rk = pd.read_csv(sal / "ranking.csv")
    ref = _json(sal / "fase2" / "referentes_andres.json", {"referentes": [], "busqueda": {"corrida_actual": {}}, "corrida": 0, "generado": ""})
    hist = _json(estado / "historial_corridas.json", {})
    k = ref["busqueda"].get("corrida_actual", {})
    n_ranking, n_vende = len(rk), int(rk["vende"].sum())
    kp = [(n_ranking, "videos en el ranking"), (n_vende, "venden (no son modelo)"), (len(ref["referentes"]), "referentes con guion"),
          (k.get("shorts_nuevos", 0), "Shorts nuevos en la última corrida"), (k.get("guiones_nuevos", 0), "guiones nuevos"),
          (len(hist), "corridas registradas")]
    kp_html = "".join(f'<div class="kpi"><b>{n0(a)}</b><span class="small mut">{e(b)}</span></div>' for a, b in kp)
    html = f"""<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light dark"><title>Plan de contenido para @andresbilbao</title><style>{CSS}</style></head><body><main>
<h1>Plan de contenido para @andresbilbao: más alcance y más seguidores</h1>
<p class="mut">Uso interno de 30X. Fase 1: qué funciona ya en sus videos. Fase 2: Shorts virales de YouTube del mismo tema, con guiones
transpuestos a su mundo. Cada cifra sale del cálculo sobre <code>posts.csv</code>, el vault y YouTube; los guiones y los juicios los escribe Gemini
con topes puestos por código. Detalle: {link("informe.html", "informe de la fase 1")} · {link("fase2/referentes_andres.html", "informe de la fase 2")}.
Corrida {e(ref.get("corrida"))}, generada {e(str(ref.get("generado", ""))[:16].replace("T", " "))} UTC.</p>
<div class="grid">{kp_html}</div>
<h2>1. Qué tema trabajar y por qué</h2>{seccion_tema(sem, temas, n_ranking, n_vende)}
<h2>2. Sus mejores videos (sin los que venden)</h2>{seccion_mejores(sem)}
<h2>3. La receta que rinde</h2>{seccion_receta(sem, rasgos)}
<h2>4. Ángulos de Andrés</h2><p>Términos más sobre-representados en los mejores videos del tema frente al resto del catálogo que no vende (de ahí salen las búsquedas
y las situaciones de cada guion): <b>{e(", ".join(x["termino"] for x in sem["temas"][0]["angulos"]["bigramas"] + sem["temas"][0]["angulos"]["unigramas"][:10]))}</b>.</p>
<h2>5. Referentes de YouTube con su guion</h2>{seccion_referentes(ref)}
<h2>6. Historial de corridas</h2>{seccion_historial(hist)}
<p class="small mut">Límites: muestra chica por tema (41 videos en el #1); los rasgos los clasificó un modelo al armar el vault; las vistas son una foto del día
de la descarga; los guiones son borradores y nada de lo que dicen sobre la experiencia de Andrés está confirmado. No predicen vistas.</p>
</main></body></html>"""
    out = sal / "andres.html"
    out.write_text(html, encoding="utf-8")
    return out


if __name__ == "__main__":
    print("escrito:", generar())
