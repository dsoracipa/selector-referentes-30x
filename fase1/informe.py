"""Genera informe.html: un solo archivo, sin CDN, legible en móvil y con modo oscuro."""
from html import escape

import pandas as pd

from calculo import NOMBRES_SENAL, SENALES, fmt_num

CSS = """
:root{--bg:#fafaf7;--fg:#1d2330;--mut:#667085;--card:#fff;--line:#e4e7ec;--acc:#2f6fed;--bar:#2f6fed;--bar0:#e8ecf4;
--ok:#12805c;--warn:#b54708;--bad:#b42318;--chip:#eef2ff}
@media (prefers-color-scheme:dark){:root{--bg:#12151c;--fg:#e6e9f0;--mut:#9aa4b5;--card:#1b1f29;--line:#2c3240;
--acc:#7aa2ff;--bar:#7aa2ff;--bar0:#2a3040;--ok:#4cd3a3;--warn:#f5a45a;--bad:#ff8a80;--chip:#262d44}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
main{max-width:980px;margin:0 auto;padding:16px}
h1{font-size:1.6rem;margin:.2em 0}h2{font-size:1.25rem;margin:1.6em 0 .5em;border-bottom:1px solid var(--line);padding-bottom:.25em}
h3{font-size:1.05rem;margin:1.1em 0 .3em}
a{color:var(--acc);word-break:break-word}
p,li{max-width:70ch}.mut{color:var(--mut)}.small{font-size:.88rem}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}
.kpi{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px 12px}
.kpi b{display:block;font-size:1.4rem}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px 14px;margin:10px 0}
.card h3{margin:0 0 4px}.head{display:flex;gap:10px;align-items:baseline;flex-wrap:wrap}
.rank{font-weight:700;color:var(--mut);min-width:2.2em}.score{margin-left:auto;font-weight:700;font-size:1.2rem}
.chip{display:inline-block;padding:1px 9px;border-radius:99px;background:var(--chip);font-size:.8rem;margin-left:4px}
.chip.v{color:var(--ok)}.chip.j{color:var(--acc)}.chip.i{color:var(--warn)}
.bars{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:2px 16px;margin-top:8px}
.bar{display:grid;grid-template-columns:7.2em 1fr 2.4em;gap:6px;align-items:center;font-size:.82rem}
.bar i{display:block;height:8px;background:var(--bar0);border-radius:4px;overflow:hidden}
.bar i s{display:block;height:100%;background:var(--bar)}
.bar span:last-child{text-align:right;color:var(--mut)}
.wrap{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:.88rem;background:var(--card)}
th,td{border-bottom:1px solid var(--line);padding:6px 8px;text-align:left;vertical-align:top}
th{white-space:nowrap}td.n,th.n{text-align:right;white-space:nowrap}
tr.dim td{color:var(--mut)}
.callout{border-left:4px solid var(--acc);background:var(--card);padding:10px 14px;border-radius:0 10px 10px 0;margin:10px 0}
.callout.warn{border-color:var(--warn)}
code{background:var(--chip);padding:0 4px;border-radius:4px}
details{margin:8px 0}summary{cursor:pointer;color:var(--acc)}
@media (max-width:560px){.bar{grid-template-columns:6.2em 1fr 2.2em}.score{margin-left:0}}
"""


def e(x):
    return escape(str(x), quote=True)


def n0(x):
    return fmt_num(x, 0)


def chip(et):
    if not et:
        return ""
    cls = {"Viral completo": "v", "Joya escondida": "j", "Inflado por comentarios": "i"}.get(et, "")
    return f'<span class="chip {cls}">{e(et)}</span>'


def chip_vende(fila):
    if not fila.get("vende"):
        return ""
    return f' <span class="chip i" title="{e(fila.get("vende_motivo", ""))}">vende</span>'


def link(url, texto):
    return f'<a href="{e(url)}" target="_blank" rel="noopener noreferrer">{e(texto)}</a>'


def barras(fila):
    out = []
    for k in SENALES:
        p = fila[f"p_{k}"]
        if pd.isna(p):
            out.append(f'<div class="bar"><span>{e(NOMBRES_SENAL[k])}</span><i></i><span>–</span></div>')
        else:
            out.append(f'<div class="bar"><span>{e(NOMBRES_SENAL[k])}</span><i><s style="width:{p:.0f}%"></s></i>'
                       f'<span>{p:.0f}</span></div>')
    return '<div class="bars">' + "".join(out) + "</div>"


def tarjeta(fila, pos=None, extra=""):
    pos = fila["posicion"] if pos is None else pos
    tema = fila["tema_principal"] or "sin tema"
    return (
        f'<div class="card"><div class="head"><span class="rank">#{pos}</span>'
        f'<h3>{link(fila["permalink"], fila["titulo"] or fila["id"])}</h3>{chip(fila["etiqueta"])}{chip_vende(fila)}'
        f'<span class="score">{fmt_num(fila["puntaje"], 1)}</span></div>'
        f'<div class="small mut">{n0(fila["views"])} vistas · alcance {n0(fila["reach"])} · tema: {e(tema)}'
        f' · {str(fila["fecha"])[:10]}</div>'
        f'<div>{e(fila["porque"])}</div>{barras(fila)}{extra}</div>')


def tabla(cabeceras, filas, numericas=()):
    th = "".join(f'<th class="{"n" if i in numericas else ""}">{e(h)}</th>' for i, h in enumerate(cabeceras))
    trs = []
    for f in filas:
        clase = ""
        if isinstance(f, tuple) and len(f) == 2 and isinstance(f[1], str) and f[1] == "dim":
            f, clase = f[0], ' class="dim"'
        tds = "".join(f'<td class="{"n" if i in numericas else ""}">{c}</td>' for i, c in enumerate(f))
        trs.append(f"<tr{clase}>{tds}</tr>")
    return f'<div class="wrap"><table><thead><tr>{th}</tr></thead><tbody>{"".join(trs)}</tbody></table></div>'


def _tabla_temas(r):
    t = r["temas"]
    filas = []
    for x in t.itertuples():
        filas.append([x.posicion, e(x.tema), x.n, fmt_num(x.indice, 1), fmt_num(x.puntaje_mediano, 1),
                      fmt_num(x.pct_top20, 0) + " %", fmt_num(x.alcance_ajustado_mediano, 2) + "x",
                      fmt_num(x.compartidos_mediano_pct, 2) + " %", fmt_num(x.guardados_mediano_pct, 2) + " %",
                      fmt_num(x.iqr_puntaje, 1)])
    return tabla(["#", "Tema", "Videos", "Índice", "Puntaje mediano", "% en top 20", "Alcance ajust. mediano",
                  "Compartidos mediano", "Guardados mediano", "Rango intercuartil"], filas,
                 numericas=(0, 2, 3, 4, 5, 6, 7, 8, 9))


def _perfil_html(p, pos):
    dom = p["dominantes"]
    nombres = {"hook_tipo": "Gancho (hook_tipo)", "formato": "Formato", "estructura": "Estructura"}
    dom_li = "".join(
        f'<li><b>{nombres[k]}:</b> {e(v["valor"] or "–")} ({v["n"]} de {v["de"]}, {fmt_num(v["pct"], 0)} %)</li>'
        for k, v in dom.items())
    sec = ", ".join(f"{e(t)} ({n})" for t, n in p["temas_secundarios"]) or "–"
    tags = ", ".join(f"#{e(t)} ({n})" for t, n in p["hashtags"]) or "–"
    q_es = "".join(f"<li>{e(q['texto'])}</li>" for q in p["busquedas"] if q["idioma"] == "es")
    q_en = "".join(f"<li>{e(q['texto'])}</li>" for q in p["busquedas"] if q["idioma"] == "en")
    filas = [[i, link(v.permalink, v.titulo or v.id), fmt_num(v.puntaje, 1), chip(v.etiqueta), n0(v.views)]
             for i, v in enumerate(p["mejores_videos"].itertuples(), 1)]
    ang = p["angulos"]

    def _li(lst):
        return "".join(
            f"<li><b>{e(x['termino'])}</b>: en {x['docs_mejores']} de {ang['n_mejores']} mejores "
            f"({fmt_num(x['pct_mejores'], 0)} %) y {x['docs_resto']} de {ang['n_resto']} del resto "
            f"({fmt_num(x['pct_resto'], 1)} %), z {fmt_num(x['z'], 1)}</li>" for x in lst)
    ang_html = (
        "<p><b>Ángulos del tema</b> (términos de título, caption e insights más sobre-representados en la mitad de "
        "arriba del tema, sin los que venden, frente al resto del catálogo que no vende; sin IA):</p>"
        f'<div class="grid"><div class="card"><b>Palabras</b><ul>{_li(ang["unigramas"])}</ul></div>'
        f'<div class="card"><b>Pares de palabras</b><ul>{_li(ang["bigramas"]) or "<li>ninguno con z suficiente</li>"}</ul></div></div>'
        "<p><b>Búsquedas nuevas desde los ángulos:</b> "
        + ", ".join(f"<code>{e(q)}</code>" for q in p["busquedas_angulos"]) + "</p>")
    return (
        f'<h3>#{pos} · {e(p["tema"])} ({p["n"]} videos)</h3>'
        f'<p><b>5 mejores videos</b> (sin los {p["n_vende"]} del tema que venden)</p>'
        f'{tabla(["", "Video", "Puntaje", "Etiqueta", "Vistas"], filas, numericas=(0, 2, 4))}'
        f'{ang_html}<p><b>Temas secundarios más comunes:</b> {sec}<p><b>Hashtags más comunes:</b> {tags}</p>'
        f'<p><b>Rasgos dominantes</b> entre la mitad mejor del tema:</p><ul>{dom_li}</ul>'
        f'<p><b>Búsquedas sugeridas para YouTube Shorts</b> (armadas por plantillas, sin IA):</p>'
        f'<div class="grid"><div class="card"><b>Español</b><ul>{q_es}</ul></div>'
        f'<div class="card"><b>Inglés</b><ul>{q_en or "<li>sin traducción mapeada</li>"}</ul></div></div>')


def generar(r, ruta):
    cfg = r["cfg"]
    rk = r["ranking"]
    pesos = cfg["pesos"]
    et = cfg["etiquetas"]
    temas = r["temas"]
    n_joyas = int((rk["etiqueta"] == "Joya escondida").sum())
    cuenta_et = rk["etiqueta"].replace("", "Sin etiqueta").value_counts()

    # ---- cabecera y cifras ----
    kpis = [
        (r["n_posts"], "posts en el archivo"), (r["n_tipo"], "son VIDEO"),
        (r["n_aparece"], "con Andrés en cámara"), (r["n_con_metricas"], "con vistas y alcance"),
        (r["n_maduracion"], "en maduración (aparte)"), (r["n_grupos_repost"], "grupos de reposts"),
        (r["n_bajo_minimo"], f"bajo {n0(r['minimo_vistas'])} vistas"), (r["n_limpio"], "videos en el ranking"),
        (r["n_vende"], "del ranking venden (marcados)"),
    ]
    kp = "".join(f'<div class="kpi"><b>{n0(a)}</b><span class="small mut">{e(b)}</span></div>' for a, b in kpis)

    # ---- cómo se puntúa ----
    explic = {
        "alcance_ajustado": ("Vistas ÷ mediana de vistas de la cuenta en ±%d días." % cfg["alcance_ajustado"]["ventana_dias"],
                             "Corrige la edad del video y el momento de la cuenta: 100 mil vistas pesan distinto en 2025 que en 2026."),
        "compartidos": ("Compartidos ÷ alcance.", "Compartir es el gesto que trae gente nueva."),
        "guardados": ("Guardados ÷ alcance.", "Guardar dice 'quiero volver a esto': señal de valor."),
        "retencion": ("(Tiempo medio visto ÷ duración), entre 0 y 1.", "Mide si el video sostiene a la gente."),
        "gancho": ("100 − skip_rate (%).", "Mide si pasan de los primeros segundos."),
        "likes": ("Likes ÷ alcance.", "Señal barata y común; pesa poco."),
        "comentarios": ("Comentarios ÷ alcance, ×%s si el caption los pide." % fmt_num(cfg["comentarios"]["factor_pide_comentar"], 1),
                        "Los comentarios pedidos ('comenta X') inflan la cifra sin medir calidad."),
    }
    filas = [[e(NOMBRES_SENAL[k]), fmt_num(pesos[k] * 100, 0) + " %", e(explic[k][0]), e(explic[k][1])] for k in SENALES]
    t_senales = tabla(["Señal", "Peso", "Cómo se calcula", "Por qué"], filas, numericas=(1,))

    v, j, i = et["viral_completo"], et["joya_escondida"], et["inflado_por_comentarios"]
    como = f"""
<p>Cada señal se pasa a un <b>percentil 0-100</b> dentro de los {n0(r['n_limpio'])} videos del ranking (100 = el mejor).
El <b>puntaje</b> es la suma ponderada de esos percentiles. Si a un video le falta una señal
(hoy: {n0(r['n_sin_duracion'])} videos sin duración), se re-normalizan los pesos con las que sí tiene.</p>
{t_senales}
<h3>Limpieza antes de puntuar</h3>
<ul>
<li><b>En maduración:</b> videos con menos de {cfg['limpieza']['dias_maduracion']} días respecto al post más reciente
({r['ultimo_post']:%Y-%m-%d}) van aparte ({n0(r['n_maduracion'])}).</li>
<li><b>Reposts:</b> se agrupan los videos cuyos primeros {cfg['limpieza']['reposts']['caracteres']} caracteres de transcripción
(normalizada) son al menos {fmt_num(cfg['limpieza']['reposts']['similitud'] * 100, 0)} % iguales. Queda la versión con más vistas;
hay {n0(r['n_grupos_repost'])} grupos y {n0(r['n_descartados_repost'])} copias fuera del ranking.</li>
<li><b>Mínimo de vistas:</b> {n0(r['minimo_vistas'])} (percentil {cfg['limpieza']['minimo_vistas_percentil']} de los videos que quedan), para que
las tasas no salgan de muestras chicas. Quedan fuera {n0(r['n_bajo_minimo'])}.</li>
</ul>
<h3>Etiquetas</h3>
<ul>
<li><span class="chip v">Viral completo</span> percentil de alcance ajustado ≥ {v['alcance_pct_min']} y percentil de calidad ≥ {v['calidad_pct_min']}.</li>
<li><span class="chip j">Joya escondida</span> calidad ≥ percentil {j['calidad_pct_min']} pero alcance ajustado bajo la mediana (percentil &lt; {j['alcance_pct_max']}).
Calidad = promedio ponderado de compartidos, guardados y retención.</li>
<li><span class="chip i">Inflado por comentarios</span> el caption (o el CTA del vault) pide comentar, sus comentarios sin castigo están en el percentil ≥ {i['comentarios_pct_min']}
y el resto de señales promedia por debajo del percentil {i['resto_pct_max']}.</li>
</ul>
<p class="small mut">Resultado: {", ".join(f"{e(k)}: {n0(v_)}" for k, v_ in cuenta_et.items())}.</p>"""

    # ---- top 20 ----
    top20 = "".join(tarjeta(f) for _, f in rk.head(20).iterrows())

    # ---- joyas ----
    joyas = rk[rk["etiqueta"] == "Joya escondida"].sort_values("p_calidad", ascending=False)
    joyas_html = "".join(tarjeta(f) for _, f in joyas.iterrows()) or "<p>No hay joyas con las reglas actuales.</p>"

    # ---- mejor tema ----
    if len(temas) >= 2:
        a, b = temas.iloc[0], temas.iloc[1]
        prob = r["prob_gana_1_sobre_2"]
        lect = r["lectura_margen"]
        claro = lect == "claro"
        mejor_pm = temas.sort_values("puntaje_mediano", ascending=False).iloc[0]
        mejor_top = temas.sort_values("pct_top20", ascending=False).iloc[0]
        mejor_alc = temas.sort_values("alcance_ajustado_mediano", ascending=False).iloc[0]
        grande = temas.sort_values("n", ascending=False).iloc[0]
        wi = cfg["temas"]["indice"]
        tema_html = f"""
<div class="callout {'' if claro else 'warn'}"><b>Mejor tema: {e(a['tema'])}</b> ({int(a['n'])} videos).
Índice {fmt_num(a['indice'], 1)} contra {fmt_num(b['indice'], 1)} del #2 ({e(b['tema'])}, {int(b['n'])} videos):
diferencia de {fmt_num(a['indice'] - b['indice'], 1)} puntos.
Al remuestrear los videos de cada tema {n0(cfg['temas']['bootstrap']['remuestreos'])} veces, el #1 gana al #2 el
{fmt_num(prob * 100, 0)} % de las veces. <b>Margen: {e(lect)}.</b></div>
<p>Cifras clave del #1: puntaje mediano <b>{fmt_num(a['puntaje_mediano'], 1)}</b>,
<b>{fmt_num(a['pct_top20'], 0)} %</b> de sus videos en el top 20 %,
alcance ajustado mediano <b>{fmt_num(a['alcance_ajustado_mediano'], 2)}x</b> la normalidad de la cuenta.</p>
<p>Mirando un solo criterio: por puntaje mediano, {e(mejor_pm['tema'])} ({fmt_num(mejor_pm['puntaje_mediano'], 1)});
por % en top 20, {e(mejor_top['tema'])} ({fmt_num(mejor_top['pct_top20'], 0)} %, {int(mejor_top['n'])} videos);
por alcance ajustado, {e(mejor_alc['tema'])} ({fmt_num(mejor_alc['alcance_ajustado_mediano'], 2)}x).
El tema con más videos es {e(grande['tema'])} ({int(grande['n'])}).</p>
<p class="small mut"><b>Índice</b> = {fmt_num(wi['puntaje_mediano'], 1)} × puntaje mediano + {fmt_num(wi['pct_top'], 1)} × % de videos en el top
{fmt_num(cfg['temas']['top_fraccion'] * 100, 0)} % (puntaje ≥ {fmt_num(r['umbral_top20'], 1)}) + {fmt_num(wi['consistencia'], 1)} × consistencia,
con consistencia = 100 − rango intercuartil del puntaje. Solo temas distintos de «{e(', '.join(cfg['temas']['excluir']))}»
con al menos {cfg['temas']['minimo_videos']} videos en el ranking.</p>
<h3>Tabla de temas</h3>{_tabla_temas(r)}
{''.join(_perfil_html(p, i) for i, p in enumerate(r['perfiles'][:2], 1))}
<p class="small mut">Los temas #3 y #4 y todas sus búsquedas están en <code>semillas.json</code>.</p>"""
    else:
        tema_html = "<p>No hay temas con suficientes videos.</p>"

    # ---- rasgos ----
    rs = r["rasgos"]
    conf = rs[rs["confiable"]]
    def fila_rasgo(x):
        return [e(x.rasgo), e(x.valor), x.n_con, x.n_en_top, fmt_num(x.pct_en_top, 0) + " %", fmt_num(x.pct_en_resto, 0) + " %",
                fmt_num(x.lift, 1) + "x", fmt_num(x.puntaje_mediano_con, 1), fmt_num(x.puntaje_mediano_sin, 1),
                fmt_num(x.alcance_ajustado_mediano_con, 2) + "x", fmt_num(x.alcance_ajustado_mediano_sin, 2) + "x",
                "sí" if x.confiable else "no (n&lt;%d)" % cfg["rasgos"]["minimo_n"]]
    cab = ["Rasgo", "Valor", "n con", "n en top", "% del top", "% del resto", "Lift", "Puntaje med. con",
           "Puntaje med. sin", "Alcance ajust. con", "Alcance ajust. sin", "Confiable"]
    num = (2, 3, 4, 5, 6, 7, 8, 9, 10)
    ef = r["efectos"]

    def _efecto(col, nombre):
        x = ef[col]
        return (f"<li><b>{nombre}</b>: {x['n_con']} videos con el rasgo y {x['n_sin']} sin. Puntaje mediano "
                f"{fmt_num(x['puntaje_con'], 1)} contra {fmt_num(x['puntaje_sin'], 1)}; alcance ajustado mediano "
                f"{fmt_num(x['alcance_ajustado_con'], 2)}x contra {fmt_num(x['alcance_ajustado_sin'], 2)}x; compartidos medianos "
                f"{fmt_num(x['compartidos_con'] * 100, 2)} % contra {fmt_num(x['compartidos_sin'] * 100, 2)} % "
                f"(razón {fmt_num(x['razon_compartidos'], 2)}x).</li>")
    efecto_html = ("<h3>Dos rasgos calculados por el código</h3><ul>"
                   + _efecto("numero_primera_frase", "Número en la primera frase")
                   + _efecto("vende", "Vende (programa, «comenta X», aplica, link de venta)") + "</ul>"
                   "<p class=\"small mut\">Se miden con el puntaje y con el alcance ajustado (vistas ÷ mediana de la cuenta "
                   "en ±30 días), no con vistas brutas, que dependen de la época del video.</p>")
    top_r = [fila_rasgo(x) for x in conf.head(15).itertuples()]
    bajo_r = [fila_rasgo(x) for x in conf.sort_values("lift").head(8).itertuples()]
    resto_r = [(fila_rasgo(x), "dim") for x in rs[~rs["confiable"]].head(30).itertuples()]
    rasgos_html = f"""
<p>Lift = qué parte del <b>top {fmt_num(cfg['rasgos']['top_fraccion'] * 100, 0)} %</b> tiene el rasgo ÷ qué parte del resto lo tiene.
Un lift de 2x significa que el rasgo aparece el doble de veces entre los mejores. «Confiable» exige al menos
{cfg['rasgos']['minimo_n']} videos con y sin el rasgo. Los rasgos los puso Claude al clasificar el vault.</p>
{efecto_html}
<h3>Los que más empujan (confiables)</h3>{tabla(cab, top_r, numericas=num)}
<h3>Los que más restan (confiables)</h3>{tabla(cab, bajo_r, numericas=num)}
<details><summary>Rasgos con muestra chica (no confiables)</summary>{tabla(cab, resto_r, numericas=num)}</details>"""

    # ---- reposts ----
    g = r["grupos_repost"].copy()
    g["ratio"] = g["vistas_mejor_version"] / g["vistas_peor_version"].where(g["vistas_peor_version"] > 0)
    g = g.sort_values("vistas_mejor_version", ascending=False).head(10)
    filas = [[link(x.permalink, x.titulo or x.id), x.n_versiones, n0(x.vistas_mejor_version), n0(x.vistas_peor_version),
              fmt_num(x.ratio, 0) + "x"] for x in g.itertuples()]
    rep_html = (f"<p>Mismo contenido publicado varias veces: las vistas cambian muchísimo entre copias. En el ranking cuenta solo la mejor.</p>"
                + tabla(["Video (mejor versión)", "Versiones", "Vistas mejor", "Vistas peor", "Mejor ÷ peor"], filas, numericas=(1, 2, 3, 4)))

    # ---- maduración ----
    mad = r["en_maduracion"].sort_values("views", ascending=False).head(5)
    filas = [[link(x.permalink, x.titulo or x.id), str(x.fecha)[:10], n0(x.views), e(x.tema_principal or "–")] for x in mad.itertuples()]
    mad_html = (f"<p>{n0(r['n_maduracion'])} videos con menos de {cfg['limpieza']['dias_maduracion']} días: sus cifras todavía cambian. "
                f"Lista completa en <code>en_maduracion.csv</code>. Los 5 con más vistas hasta ahora:</p>"
                + tabla(["Video", "Fecha", "Vistas", "Tema"], filas, numericas=(2,)))

    limites = f"""<ul>
<li><b>Rasgos y temas los puso Claude</b> al leer cada transcripción; pueden tener errores o sesgos de clasificación.</li>
<li><b>Las vistas son una foto del día de la descarga:</b> los videos recientes siguen sumando.</li>
<li><b>Muestra pequeña:</b> varios temas tienen entre {cfg['temas']['minimo_videos']} y 15 videos; un par de éxitos mueve su puntaje.
Mira siempre la columna «Videos».</li>
<li><b>Correlación no es causa:</b> que un rasgo aparezca más en el top no prueba que lo cause. Puede ir junto con otra cosa
(por ejemplo, un invitado famoso o una época de más alcance).</li>
<li><b>Los percentiles son relativos a este set:</b> «100» significa el mejor de estos {n0(r['n_limpio'])}, no un valor absoluto.</li>
<li><b>Las reglas de repost son aproximadas:</b> dos videos distintos con la misma frase inicial se tratan como uno.</li>
<li><b>Hay {n0(r['n_aparece'] - r['n_con_metricas'])} videos con Andrés en cámara sin métricas</b> que no entran al análisis.</li>
<li>Las búsquedas sugeridas salen de plantillas sobre temas, hashtags y títulos; no garantizan hallar Shorts virales.</li>
</ul>"""

    html = f"""<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light dark"><title>Mejores videos y mejor tema · @andresbilbao</title>
<style>{CSS}</style></head><body><main>
<h1>Mejores videos y mejor tema · @andresbilbao</h1>
<p class="mut">Uso interno de 30X. Datos del {r['ultimo_post']:%Y-%m-%d} hacia atrás. Todo sale del cálculo sobre <code>posts.csv</code> y el vault; no se usó ninguna IA ni API.</p>
<div class="grid">{kp}</div>
<h2>1. Cómo se puntúa</h2>{como}
<h2>2. Top 20 videos</h2>{top20}
<h2>3. Joyas escondidas ({n_joyas})</h2>
<p>Calidad alta (se comparten, se guardan, se ven completos) pero poco alcance: candidatas a republicar.</p>{joyas_html}
<h2>4. Mejor tema</h2>{tema_html}
<h2>5. Rasgos ganadores</h2>{rasgos_html}
<h2>6. Reposts más llamativos</h2>{rep_html}
<h2>7. En maduración</h2>{mad_html}
<h2>8. Límites honestos</h2>{limites}
</main></body></html>"""
    with open(ruta, "w", encoding="utf-8") as f:
        f.write(html)
