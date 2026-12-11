"""Cálculo puro (sin entrada/salida de archivos): limpieza, señales, puntaje, etiquetas, rasgos y temas."""
import re
import unicodedata
from collections import Counter
from difflib import SequenceMatcher

import numpy as np
import pandas as pd

SENALES = ["alcance_ajustado", "compartidos", "guardados", "retencion", "gancho", "likes", "comentarios"]
NOMBRES_SENAL = {
    "alcance_ajustado": "Alcance ajustado",
    "compartidos": "Compartidos",
    "guardados": "Guardados",
    "retencion": "Retención",
    "gancho": "Gancho",
    "likes": "Likes",
    "comentarios": "Comentarios",
}


# ---------- utilidades básicas ----------

def sin_tildes(txt):
    txt = unicodedata.normalize("NFKD", str(txt))
    return "".join(c for c in txt if not unicodedata.combining(c))


def percentil(serie):
    """Percentil 0-100 dentro de la serie (0 = el peor, 100 = el mejor). Los NaN quedan NaN."""
    s = pd.Series(serie, dtype=float)
    n = s.notna().sum()
    if n == 0:
        return s
    if n == 1:
        return s.where(s.isna(), 50.0)
    return (s.rank(method="average") - 1) / (n - 1) * 100


def retencion(avg_watch_ms, duracion_s):
    """Fracción del video que se ve, recortada a [0, 1]. NaN si falta la duración o es 0."""
    avg = pd.Series(avg_watch_ms, dtype=float)
    dur = pd.Series(duracion_s, dtype=float)
    dur = dur.where(dur > 0)
    return ((avg / 1000.0) / dur).clip(lower=0, upper=1)


def tasa(numerador, reach):
    r = pd.Series(reach, dtype=float)
    return pd.Series(numerador, dtype=float) / r.where(r > 0)


def puntaje_ponderado(pcts, pesos):
    """Suma ponderada fila a fila; ignora señales NaN y re-normaliza con los pesos que sí hay.

    pcts: DataFrame con una columna por señal (percentiles 0-100)."""
    w = pd.Series({k: pesos[k] for k in pcts.columns})
    disponible = pcts.notna()
    suma_w = disponible.mul(w, axis=1).sum(axis=1)
    suma = pcts.fillna(0).mul(w, axis=1).sum(axis=1)
    return (suma / suma_w.where(suma_w > 0)).astype(float)


def fmt_num(x, dec=1):
    """Número con coma decimal y punto de miles (formato del informe)."""
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "–"
    s = f"{x:,.{dec}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


# ---------- comentarios que se piden ----------

def compilar_patrones(patrones):
    return [re.compile(p) for p in patrones]


def pide_comentar(caption, cta_tipo, patrones, cta_tipos):
    if cta_tipo in cta_tipos:
        return True
    if not isinstance(caption, str) or not caption.strip():
        return False
    t = sin_tildes(caption).lower()
    return any(p.search(t) for p in patrones)


# ---------- reposts ----------

def normalizar_transcripcion(txt, caracteres=80):
    """Minúsculas, sin tildes ni signos, espacios colapsados; devuelve los primeros N caracteres."""
    if not isinstance(txt, str):
        return ""
    t = sin_tildes(txt).lower()
    t = re.sub(r"\[[^\]]*\]", " ", t)  # marcas tipo [outro musical]
    t = re.sub(r"[^a-z0-9]+", " ", t).strip()
    return t[:caracteres]


def agrupar_reposts(prefijos, similitud=0.90, minimo_caracteres=40):
    """Agrupa prefijos casi iguales (union-find). Devuelve una lista con el id de grupo por posición.

    Prefijos de menos de `minimo_caracteres` quedan solos (frases genéricas)."""
    n = len(prefijos)
    padre = list(range(n))

    def buscar(i):
        while padre[i] != i:
            padre[i] = padre[padre[i]]
            i = padre[i]
        return i

    candidatos = [i for i, p in enumerate(prefijos) if len(p) >= minimo_caracteres]
    for a_idx, i in enumerate(candidatos):
        for j in candidatos[a_idx + 1:]:
            if buscar(i) == buscar(j):
                continue
            sm = SequenceMatcher(None, prefijos[i], prefijos[j])
            if sm.real_quick_ratio() >= similitud and sm.quick_ratio() >= similitud and sm.ratio() >= similitud:
                padre[buscar(j)] = buscar(i)
    return [buscar(i) for i in range(n)]


def resolver_reposts(df, caracteres, similitud, minimo_caracteres):
    """Marca el grupo de cada fila, deja el de más vistas y anota n_versiones / vistas de la peor versión.

    Devuelve (representantes, descartados, grupos) donde grupos tiene una fila por grupo con >1 versión."""
    df = df.copy().reset_index(drop=True)
    pref = [normalizar_transcripcion(t, caracteres) for t in df["transcripcion"]]
    df["grupo_repost"] = agrupar_reposts(pref, similitud, minimo_caracteres)
    df["prefijo"] = pref
    df["n_versiones"] = df.groupby("grupo_repost")["id"].transform("count")
    df["vistas_peor_version"] = df.groupby("grupo_repost")["views"].transform("min")
    df["vistas_mejor_version"] = df.groupby("grupo_repost")["views"].transform("max")
    orden = df.sort_values(["grupo_repost", "views"], ascending=[True, False])
    keep_idx = orden.drop_duplicates("grupo_repost", keep="first").index
    reps = df.loc[df.index.isin(keep_idx)].copy()
    desc = df.loc[~df.index.isin(keep_idx)].copy()
    grupos = reps[reps["n_versiones"] > 1].copy()
    return reps, desc, grupos


# ---------- alcance ajustado ----------

def mediana_ventana(fechas, vistas, ventana_dias=30, minimo_vecinos=5):
    """Mediana de vistas de los otros videos dentro de ±ventana_dias. Si hay pocos, la mediana global."""
    t = pd.to_datetime(pd.Series(fechas))  # fechas sin zona horaria (el llamador la quita)
    dias = ((t - t.min()).dt.total_seconds() / 86400.0).to_numpy()
    v = np.asarray(vistas, dtype=float)
    glob = float(np.nanmedian(v)) if len(v) else np.nan
    out = np.empty(len(v))
    for i in range(len(v)):
        m = (np.abs(dias - dias[i]) <= ventana_dias)
        m[i] = False
        vecinos = v[m]
        out[i] = np.median(vecinos) if len(vecinos) >= minimo_vecinos else glob
    return out


# ---------- señales y puntaje ----------

def calcular_senales(df, cfg, mediana_cuenta):
    """df: videos del set limpio (con duration_s opcional). mediana_cuenta: mediana de ventana por fila."""
    out = df.copy()
    out["mediana_ventana"] = mediana_cuenta
    out["alcance_ajustado"] = out["views"] / out["mediana_ventana"].where(out["mediana_ventana"] > 0)
    out["compartidos"] = tasa(out["shares"], out["reach"])
    out["guardados"] = tasa(out["saved"], out["reach"])
    out["retencion"] = retencion(out["avg_watch_time_ms"], out["duration_s"])
    out["gancho"] = 100 - out["skip_rate"]
    out["likes_tasa"] = tasa(out["likes"], out["reach"])
    out["comentarios_bruto"] = tasa(out["comments"], out["reach"])
    c = cfg["comentarios"]
    pats = compilar_patrones(c["patrones_caption"])
    out["pide_comentar"] = [
        pide_comentar(cap, cta, pats, c["cta_tipos_vault"]) for cap, cta in zip(out["caption"], out["cta_tipo"])
    ]
    out["comentarios"] = out["comentarios_bruto"] * np.where(out["pide_comentar"], c["factor_pide_comentar"], 1.0)
    return out


def calcular_puntaje(df, cfg):
    """Añade p_<señal>, puntaje, calidad, etiqueta y porqué. df ya trae las señales crudas."""
    out = df.copy()
    crudo = {
        "alcance_ajustado": out["alcance_ajustado"], "compartidos": out["compartidos"],
        "guardados": out["guardados"], "retencion": out["retencion"], "gancho": out["gancho"],
        "likes": out["likes_tasa"], "comentarios": out["comentarios"],
    }
    pcts = pd.DataFrame({k: percentil(v) for k, v in crudo.items()})
    for k in SENALES:
        out[f"p_{k}"] = pcts[k]
    pesos = cfg["pesos"]
    out["puntaje"] = puntaje_ponderado(pcts, pesos)
    calidad_cols = ["compartidos", "guardados", "retencion"]
    out["calidad"] = puntaje_ponderado(pcts[calidad_cols], {k: pesos[k] for k in calidad_cols})
    out["p_calidad"] = percentil(out["calidad"])
    # percentil de comentarios sin castigo, para detectar los inflados
    out["p_comentarios_bruto"] = percentil(out["comentarios_bruto"])
    resto = [k for k in SENALES if k != "comentarios"]
    out["p_resto"] = puntaje_ponderado(pcts[resto], {k: pesos[k] for k in resto})
    out["etiqueta"] = etiquetar(out, cfg["etiquetas"])
    out["porque"] = [porque(r, out) for _, r in out.iterrows()]
    return out


def etiquetar(df, reglas):
    v, j, i = reglas["viral_completo"], reglas["joya_escondida"], reglas["inflado_por_comentarios"]
    viral = (df["p_alcance_ajustado"] >= v["alcance_pct_min"]) & (df["p_calidad"] >= v["calidad_pct_min"])
    joya = (df["p_calidad"] >= j["calidad_pct_min"]) & (df["p_alcance_ajustado"] < j["alcance_pct_max"])
    inflado = df["pide_comentar"] & (df["p_comentarios_bruto"] >= i["comentarios_pct_min"]) \
        & (df["p_resto"] < i["resto_pct_max"])
    et = np.select([viral, joya, inflado], ["Viral completo", "Joya escondida", "Inflado por comentarios"], default="")
    return et


def _veces(x):
    return f"{fmt_num(x, 1)}x"


def porque(fila, df):
    """Frase corta con las 2 señales de mayor percentil de la fila."""
    pesos_orden = {k: i for i, k in enumerate(SENALES)}  # desempate: orden de peso
    cand = [(k, fila[f"p_{k}"]) for k in SENALES if pd.notna(fila[f"p_{k}"])]
    cand.sort(key=lambda kv: (-kv[1], pesos_orden[kv[0]]))
    frases = []
    medianas = {
        "compartidos": df["compartidos"].median(), "guardados": df["guardados"].median(),
        "likes": df["likes_tasa"].median(), "comentarios": df["comentarios"].median(),
    }
    for k, _ in cand[:2]:
        if k == "alcance_ajustado":
            x = fila["alcance_ajustado"]
            frases.append(f"tuvo {_veces(x)} las vistas normales de la cuenta en esas semanas" if x >= 1.5
                          else "tuvo más vistas que lo normal de la cuenta en esas semanas")
        elif k == "retencion":
            frases.append(f"la gente ve el {fmt_num(fila['retencion'] * 100, 0)} % del video")
        elif k == "gancho":
            frases.append(f"solo el {fmt_num(fila['skip_rate'], 0)} % lo salta al empezar")
        else:
            val = fila["likes_tasa"] if k == "likes" else fila[k]
            med = medianas[k]
            x = val / med if med and med > 0 else np.nan
            verbo = {"compartidos": "lo comparten", "guardados": "lo guardan", "likes": "recibe likes",
                     "comentarios": "genera comentarios"}[k]
            if pd.notna(x) and x >= 1.5:
                frases.append(f"{verbo} {_veces(x)} más que la mediana")
            else:
                frases.append(f"{verbo} más que la mayoría")
    if not frases:
        return ""
    txt = " y ".join(frases)
    return txt[0].upper() + txt[1:] + "."


# ---------- rasgos ----------

def tabla_rasgos(df, columnas, top_fraccion=0.20, minimo_n=5):
    """Por cada valor de cada rasgo: lift (proporción en el top vs el resto) y vistas medianas con/sin."""
    umbral = df["puntaje"].quantile(1 - top_fraccion)
    es_top = df["puntaje"] >= umbral
    filas = []
    for col in columnas:
        base = df[df[col].notna()]
        n_top = int(es_top[base.index].sum())
        n_resto = int((~es_top[base.index]).sum())
        for valor, sub in base.groupby(col):
            con = base[col] == valor
            n_con, n_sin = int(con.sum()), int((~con).sum())
            top_con = int((con & es_top[base.index]).sum())
            resto_con = int((con & ~es_top[base.index]).sum())
            p_top = top_con / n_top if n_top else np.nan
            p_resto = resto_con / n_resto if n_resto else np.nan
            lift = p_top / p_resto if p_resto and p_resto > 0 else np.nan
            filas.append({
                "rasgo": col, "valor": valor, "n_con": n_con, "n_sin": n_sin, "n_en_top": top_con,
                "pct_en_top": p_top * 100, "pct_en_resto": p_resto * 100, "lift": lift,
                "vistas_medianas_con": base.loc[con, "views"].median(),
                "vistas_medianas_sin": base.loc[~con, "views"].median(),
                "alcance_ajustado_mediano_con": base.loc[con, "alcance_ajustado"].median(),
                "alcance_ajustado_mediano_sin": base.loc[~con, "alcance_ajustado"].median(),
                "compartidos_mediano_con": base.loc[con, "compartidos"].median(),
                "compartidos_mediano_sin": base.loc[~con, "compartidos"].median(),
                "puntaje_mediano_sin": base.loc[~con, "puntaje"].median(),
                "puntaje_mediano_con": base.loc[con, "puntaje"].median(),
                "confiable": bool(n_con >= minimo_n and n_sin >= minimo_n),
            })
    t = pd.DataFrame(filas)
    if len(t):
        t = t.sort_values(["confiable", "lift"], ascending=[False, False], na_position="last").reset_index(drop=True)
    return t


# ---------- temas ----------

def _indice(punt_med, pct_top, iqr, w):
    consistencia = max(0.0, 100.0 - iqr)
    return w["puntaje_mediano"] * punt_med + w["pct_top"] * pct_top + w["consistencia"] * consistencia


def tabla_temas(df, cfg):
    t = cfg["temas"]
    umbral_top = df["puntaje"].quantile(1 - t["top_fraccion"])
    d = df.assign(es_top=df["puntaje"] >= umbral_top)
    d = d[d["tema_principal"].astype(str).str.len() > 0]
    d = d[~d["tema_principal"].isin(t["excluir"])]
    filas = []
    for tema, g in d.groupby("tema_principal"):
        if len(g) < t["minimo_videos"]:
            continue
        q1, q3 = g["puntaje"].quantile([0.25, 0.75])
        iqr = float(q3 - q1)
        pm = float(g["puntaje"].median())
        pt = float(g["es_top"].mean() * 100)
        filas.append({
            "tema": tema, "n": len(g), "puntaje_mediano": pm, "pct_top20": pt,
            "alcance_ajustado_mediano": float(g["alcance_ajustado"].median()),
            "compartidos_mediano_pct": float(g["compartidos"].median() * 100),
            "guardados_mediano_pct": float(g["guardados"].median() * 100),
            "iqr_puntaje": iqr, "consistencia": max(0.0, 100 - iqr),
            "indice": _indice(pm, pt, iqr, t["indice"]),
        })
    tab = pd.DataFrame(filas)
    if len(tab):
        tab = tab.sort_values("indice", ascending=False).reset_index(drop=True)
        tab.insert(0, "posicion", range(1, len(tab) + 1))
    return tab, d


def margen_bootstrap(d, tema_a, tema_b, cfg):
    """Probabilidad de que tema_a tenga mayor índice que tema_b al remuestrear sus videos."""
    t = cfg["temas"]
    rng = np.random.default_rng(t["bootstrap"]["semilla"])
    B = t["bootstrap"]["remuestreos"]
    pa = d.loc[d["tema_principal"] == tema_a, ["puntaje", "es_top"]].to_numpy(dtype=float)
    pb = d.loc[d["tema_principal"] == tema_b, ["puntaje", "es_top"]].to_numpy(dtype=float)
    gana = 0
    for _ in range(B):
        ia = _indice_muestra(pa[rng.integers(0, len(pa), len(pa))], t["indice"])
        ib = _indice_muestra(pb[rng.integers(0, len(pb), len(pb))], t["indice"])
        gana += ia > ib
    return gana / B


def _indice_muestra(m, w):
    q1, q3 = np.percentile(m[:, 0], [25, 75])
    return _indice(float(np.median(m[:, 0])), float(m[:, 1].mean() * 100), float(q3 - q1), w)


def lectura_margen(prob, cfg):
    m = cfg["temas"]["margen"]
    if prob >= m["claro"]:
        return "claro"
    if prob >= m["moderado"]:
        return "moderado"
    return "chico (casi empate)"


def mas_comunes(listas, k=8):
    c = Counter(x for lst in listas for x in lst)
    return c.most_common(k)


def dominante(serie):
    s = serie.dropna()
    if s.empty:
        return None, 0, 0.0
    vc = s.value_counts()
    return vc.index[0], int(vc.iloc[0]), float(vc.iloc[0] / len(s) * 100)


# ---------- búsquedas sugeridas (sin IA) ----------

_CTA_TITULO = re.compile(r"\b(sigue|siguenos|seguinos|sigan|envia|enviale|te dejo|comenta|comenten|link|suscri)", re.I)


def titulo_limpio(titulo, max_palabras=7):
    t = re.sub(r"[\"“”«»…\.!¡¿\?]", " ", str(titulo)).split()
    return " ".join(t[:max_palabras]).strip()


def busquedas_sugeridas(tema, secundarios, hashtags, titulos, tema_en, minimo=8, maximo=12, genericos=()):
    """Arma búsquedas para YouTube Shorts con plantillas fijas. Devuelve lista de (idioma, texto).

    genericos: hashtags que aparecen en casi todo el catálogo (no distinguen al tema); no se usan."""
    es_tema = tema.replace("-", " ")
    en_tema = tema_en.get(tema)
    sec = [s for s, _ in secundarios if s != tema][:3]
    tags = [h for h, _ in hashtags if h not in set(genericos)][:3]
    tit = []
    for t in titulos:
        tl = titulo_limpio(t)
        if not _CTA_TITULO.search(sin_tildes(t)) and len(tl.split()) >= 3:
            tit.append(tl)
    tit += [None, None, None]

    def sec_es(i):
        return f"{es_tema} {sec[i].replace('-', ' ')} shorts" if i < len(sec) else None

    def tag_es(i):
        return f"#{tags[i]} shorts" if i < len(tags) else None

    es = [f"{es_tema} shorts", tit[0], f"{es_tema} consejos", tit[1], sec_es(0), tag_es(0),
          f"{es_tema} explicado fácil", sec_es(1), tag_es(1), tit[2], sec_es(2)]
    es = [x for x in es if x]

    en = []
    if en_tema:
        en = [f"{en_tema} shorts", f"{en_tema} tips", f"{en_tema} explained"]
        for s in sec[:2]:
            x = tema_en.get(s)
            if x and x != en_tema:
                en.append(f"{en_tema} {x} shorts")
        for h in tags[:2]:
            x = tema_en.get(h)
            if x and x != en_tema:
                en.append(f"{x} shorts")
        en.append(f"best {en_tema} advice")
    # intercala ES/EN, sin repetidos, hasta el máximo
    vistos, out = set(), []
    for i in range(max(len(es), len(en))):
        for idioma, lista in (("es", es), ("en", en)):
            if i < len(lista):
                q = lista[i].strip()
                if q.lower() not in vistos:
                    vistos.add(q.lower())
                    out.append((idioma, q))
    return out[:maximo]


# ---------- videos que venden (A) ----------

def compilar_ventas(cfg_ventas):
    """Prepara la config de 'vende': regex compilados y conjuntos."""
    return {
        "programas_ignorar": set(cfg_ventas["programas_ignorar"]),
        "cta_tipos": set(cfg_ventas["cta_tipos"]),
        "objetivos": set(cfg_ventas["objetivos"]),
        "enfoques": set(cfg_ventas["enfoques"]),
        "formatos": set(cfg_ventas["formatos"]),
        "patrones": [re.compile(p) for p in cfg_ventas["patrones_texto"]],
    }


def motivos_venta(fila, v):
    """Lista de motivos por los que el video vende (vacía si no vende). `v` sale de compilar_ventas.

    Mira los rasgos del vault (programa, CTA, objetivo, enfoque, formato) y el texto del caption/CTA."""
    m = []
    prog = fila.get("menciona_programa")
    if isinstance(prog, str) and prog not in v["programas_ignorar"]:
        m.append(f"programa: {prog}")
    for col, clave, nombre in (("cta_tipo", "cta_tipos", "CTA"), ("objetivo", "objetivos", "objetivo"),
                               ("enfoque", "enfoques", "enfoque"), ("formato", "formatos", "formato")):
        val = fila.get(col)
        if isinstance(val, str) and val in v[clave]:
            m.append(f"{nombre}: {val}")
    texto = " ".join(str(fila.get(c) or "") for c in ("caption", "cta_literal"))
    t = sin_tildes(texto).lower()
    for p in v["patrones"]:
        mt = p.search(t)
        if mt:
            m.append(f"texto: «{mt.group(0)[:40].strip()}»")
            break
    return m


def marcar_ventas(df, cfg_ventas):
    """Añade `vende` (bool) y `vende_motivo` (texto) al DataFrame."""
    v = compilar_ventas(cfg_ventas)
    out = df.copy()
    ms = [motivos_venta(r, v) for r in out.to_dict("records")]
    out["vende"] = [bool(m) for m in ms]
    out["vende_motivo"] = ["; ".join(m) for m in ms]
    return out


# ---------- número en la primera frase (C) ----------

_NUMEROS_ES = (r"dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce|trece|catorce|quince|veinte|treinta|"
               r"cuarenta|cincuenta|cien|ciento|mil")
_NUM_RE = re.compile(rf"\d|\b({_NUMEROS_ES})\b")


def primera_frase(texto, max_palabras=15):
    """Primera frase del texto (hasta . ? ! o salto de línea), recortada a max_palabras palabras."""
    if not isinstance(texto, str):
        return ""
    t = re.sub(r"\[[^\]]*\]", " ", texto).strip().lstrip("¡¿ ")
    t = re.split(r"[.!?\n]", t, maxsplit=1)[0]
    return " ".join(t.split()[:max_palabras])


def numero_en_primera_frase(transcripcion, titulo="", max_palabras=15):
    """True si la primera frase hablada trae un dígito o un número en palabras ('3 cosas', 'tres frases').

    Si no hay transcripción se usa el título."""
    f = primera_frase(transcripcion, max_palabras) or primera_frase(titulo, max_palabras)
    return bool(_NUM_RE.search(sin_tildes(f).lower()))


def marcar_numero(df, max_palabras=15):
    out = df.copy()
    out["numero_primera_frase"] = [
        "sí" if numero_en_primera_frase(t, ti, max_palabras) else "no"
        for t, ti in zip(out["transcripcion"], out["titulo"])
    ]
    return out


def efecto_rasgo(df, col, valor="sí"):
    """Con y sin un rasgo: puntaje mediano, alcance ajustado mediano y compartidos medianos (no vistas brutas)."""
    con = df[df[col] == valor]
    sin = df[df[col] != valor]
    def med(g, c):
        return float(g[c].median()) if len(g) else float("nan")
    r = {"n_con": len(con), "n_sin": len(sin)}
    for c in ("puntaje", "alcance_ajustado", "compartidos"):
        r[f"{c}_con"], r[f"{c}_sin"] = med(con, c), med(sin, c)
    sin_comp = r["compartidos_sin"]
    r["razon_compartidos"] = r["compartidos_con"] / sin_comp if sin_comp and sin_comp > 0 else float("nan")
    return r


# ---------- ángulos del mejor tema (B) ----------

STOPWORDS_ES = set("""a al algo algun alguna algunas alguno algunos ante antes aqui asi aun aunque bien cada casi como con
contra cual cuales cuando cuanto de del desde donde dos e el ella ellas ello ellos en entre era eran es esa esas ese eso esos
esta estaba estan estar este esto estos estoy fue fueron ha habia han hasta hay he hoy la las le les lo los mas me mi mis mucho
muy nada ni no nos nosotros o os otra otras otro otros para pero poco por porque que quien quienes se sea ser si sido sin sobre
sois solo son soy su sus tambien tan tanto te tenemos tener tengo ti tiene tienen todo todos tu tus un una unas uno unos usted
va vamos van vas ve veces vez voy vos y ya yo cosas cosa algo hacer hace hacen haces haga puede pueden puedes poder pues entonces
ahi ahora eres somos estas estamos esas eso esto tenes queres sos sabes saber digas dice dicen decir dices dijo mismo misma
puedo quiero quieres quieren quiere nunca siempre tan tal tipo forma manera parte vas vaya sido tras mientras segun cuyo
the and of to in is you for it on that this with are be as at or an not your i my me we they what how why""".split())


def _tokens(texto):
    t = re.sub(r"#\w+|@\w+|https?://\S+", " ", str(texto).lower())   # sin hashtags, menciones ni links
    return re.findall(r"[a-záéíóúñü]+", t)


def _raiz(tok):
    """Raíz aproximada para juntar plurales y conjugaciones: sin tildes, sin 's' final, 6 letras como mucho.
    shortcut: no es un stemmer real; une 'reunión/reuniones' y 'interrumpir/interrumpen', y puede unir
    palabras raras de mismo prefijo. Subir a un stemmer (nltk/snowball) si la lista de ángulos sale confusa."""
    t = sin_tildes(tok)
    if len(t) > 4 and t.endswith("s"):
        t = t[:-1]
    return t[:6] if len(t) > 6 else t


def _terminos_doc(texto, stop, min_len=4):
    """Conjunto de términos de un documento: {(raiz,) ...} unigramas y {(raiz, raiz)} bigramas, y la forma visible."""
    toks = _tokens(texto)
    uni, bi, vis = set(), set(), {}
    prev = None
    for t in toks:
        k = sin_tildes(t)
        if len(k) < min_len or k in stop or k.rstrip("s") in stop:
            prev = None
            continue
        r = _raiz(t)
        uni.add(r)
        vis.setdefault(r, {}).setdefault(t, 0)
        vis[r][t] += 1
        if prev is not None:
            b = (prev[0], r)
            bi.add(b)
            vis.setdefault(b, {}).setdefault(f"{prev[1]} {t}", 0)
            vis[b][f"{prev[1]} {t}"] += 1
        prev = (r, t)
    return uni, bi, vis


def texto_de_video(fila):
    ins = fila.get("insights")
    ins = " ".join(ins) if isinstance(ins, list) else str(ins or "")
    return " ".join(str(fila.get(c) or "") for c in ("titulo", "caption")) + " " + ins


def z_log_odds(a, nb, b, nr, suavizado=0.5):
    """z del log-odds suavizado de aparecer en `a` de `nb` documentos (mejores) frente a `b` de `nr` (resto)."""
    lo = np.log((a + suavizado) / (nb - a + suavizado)) - np.log((b + suavizado) / (nr - b + suavizado))
    var = 1 / (a + suavizado) + 1 / (nb - a + suavizado) + 1 / (b + suavizado) + 1 / (nr - b + suavizado)
    return float(lo / np.sqrt(var))


def calcular_angulos(mejores, resto, stop_extra=(), minimo_docs=2, top_uni=12, top_bi=8, min_len=4, minimo_z=1.64):
    """Términos y bigramas más sobre-representados en `mejores` frente a `resto` (DataFrames con titulo/caption/insights).

    Cuenta documentos (no repeticiones) y ordena por z del log-odds suavizado. Sin IA."""
    stop = STOPWORDS_ES | {sin_tildes(s).lower() for s in stop_extra}
    nb, nr = len(mejores), len(resto)
    if nb == 0 or nr == 0:
        return {"unigramas": [], "bigramas": [], "n_mejores": nb, "n_resto": nr}
    def cuenta(df):
        c_u, c_b, vis = Counter(), Counter(), {}
        for fila in df.to_dict("records"):
            u, b, v = _terminos_doc(texto_de_video(fila), stop, min_len)
            c_u.update(u)
            c_b.update(b)
            for k, formas in v.items():
                d = vis.setdefault(k, {})
                for f, n in formas.items():
                    d[f] = d.get(f, 0) + n
        return c_u, c_b, vis
    mu, mb, vm = cuenta(mejores)
    ru, rb, vr = cuenta(resto)
    def ranking(cm, cr, top):
        filas = []
        for k, a in cm.items():
            if a < minimo_docs:
                continue
            b = cr.get(k, 0)
            z = z_log_odds(a, nb, b, nr)
            if z < minimo_z:                     # 1,64 = 95 % de confianza de un solo lado
                continue
            formas = {**vr.get(k, {}), **vm.get(k, {})}
            forma = max(vm.get(k, formas).items(), key=lambda kv: kv[1])[0]
            filas.append({"termino": forma, "docs_mejores": int(a), "docs_resto": int(b),
                          "pct_mejores": round(a / nb * 100, 1), "pct_resto": round(b / nr * 100, 1),
                          "z": round(z, 2)})
        filas.sort(key=lambda f: (-f["z"], -f["docs_mejores"], f["termino"]))
        return filas[:top]
    return {"unigramas": ranking(mu, ru, top_uni), "bigramas": ranking(mb, rb, top_bi),
            "n_mejores": nb, "n_resto": nr}


def queries_desde_angulos(angulos, plantillas, maximo=10):
    """Búsquedas en español armadas con plantillas fijas y los ángulos (bigramas primero porque son más específicos, luego unigramas).

    Cada plantilla lleva {a} donde va el ángulo. Se reparte una plantilla por ángulo, rotando, sin repetir."""
    terminos = [x["termino"] for x in angulos.get("bigramas", [])] + [x["termino"] for x in angulos.get("unigramas", [])]
    out, vistos, usadas = [], set(), set()
    for i, t in enumerate(terminos):
        palabras = set(sin_tildes(t).lower().split())
        if palabras <= usadas:               # un unigrama ya cubierto por un bigramas elegido no repite búsqueda
            continue
        usadas |= palabras
        q = plantillas[len(out) % len(plantillas)].format(a=t)
        if q.lower() not in vistos:
            vistos.add(q.lower())
            out.append(q)
        if len(out) >= maximo:
            break
    return out
