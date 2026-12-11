"""Selector de mejores videos de @andresbilbao y de su mejor tema.

Uso:  python fase1/selector.py [--config config.yaml] [--salida salida] [--incluir-ambiguos]
No llama a ninguna API ni IA. Solo lee el CSV y el vault; escribe únicamente en la carpeta de salida.
"""
import argparse
import json
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent                 # raíz del repo: config.yaml, salida\, rutas.py
sys.path.insert(0, str(RAIZ))

import pandas as pd  # noqa: E402
import yaml  # noqa: E402

import calculo as C  # noqa: E402
import informe  # noqa: E402
import rutas  # noqa: E402
import vault  # noqa: E402


def cargar_config(ruta):
    """Lee config.yaml y le pone encima las rutas resueltas por rutas.py."""
    with open(ruta, encoding="utf-8") as f:
        return yaml.safe_load(f)


def preparar(cfg, log=print):
    """Lee datos, limpia y calcula. Devuelve un dict con todos los resultados (DataFrames y números)."""
    r = {"cfg": cfg}
    posts = pd.read_csv(cfg["rutas"]["posts_csv"], dtype={"id": str})
    posts["fecha_dt"] = pd.to_datetime(posts["fecha"], utc=True).dt.tz_convert(None)
    ultimo = posts["fecha_dt"].max()
    r["n_posts"] = len(posts)
    r["ultimo_post"] = ultimo
    log(f"posts: {len(posts)}  último post: {ultimo:%Y-%m-%d}")

    # 1. filtro
    f = cfg["filtro"]
    es_tipo = posts["tipo"] == f["tipo"]
    base = posts[es_tipo & posts["aparece_bilbao"].isin(f["aparece_bilbao"])]
    r["n_tipo"] = int(es_tipo.sum())
    r["n_aparece"] = len(base)
    base = base[base["views"].notna() & base["reach"].notna()].copy()
    r["n_con_metricas"] = len(base)
    log(f"VIDEO={r['n_tipo']}  con aparece_bilbao={r['n_aparece']}  con vistas/reach={len(base)}")

    # 2. unión con el vault
    rasgos = cfg["rasgos"]["columnas"]
    vdf, errores = vault.leer_vault(cfg["rutas"]["vault_videos"], rasgos)
    r["n_vault"] = len(vdf)
    r["errores_vault"] = errores
    base = base.merge(vdf, on="id", how="left")
    base["en_vault"] = base["tema_principal"].notna()
    r["n_unidos_vault"] = int(base["en_vault"].sum())
    base["tema_principal"] = base["tema_principal"].fillna("")
    for c in ("temas_secundarios", "hashtags", "insights"):
        base[c] = base[c].apply(lambda x: x if isinstance(x, list) else [])
    for c in ("titulo", "quotable", "cta_literal"):
        base[c] = base[c].fillna("")
    log(f"vault: {len(vdf)} notas, {r['n_unidos_vault']} unidas al set, {len(errores)} con error")

    # 3a. en maduración
    base["dias_desde_post"] = (ultimo - base["fecha_dt"]).dt.total_seconds() / 86400
    dm = cfg["limpieza"]["dias_maduracion"]
    madura = base[base["dias_desde_post"] >= dm].copy()
    joven = base[base["dias_desde_post"] < dm].copy()
    r["n_maduracion"] = len(joven)
    r["en_maduracion"] = joven.sort_values("fecha_dt", ascending=False)
    log(f"en maduración (<{dm} días): {len(joven)}")

    # mediana de la cuenta en ventana ±30 días (calculada sobre todos los videos maduros)
    a = cfg["alcance_ajustado"]
    madura = madura.reset_index(drop=True)
    madura["mediana_ventana_cuenta"] = C.mediana_ventana(
        madura["fecha_dt"], madura["views"], a["ventana_dias"], a["minimo_vecinos"])

    # 3b. reposts
    rp = cfg["limpieza"]["reposts"]
    reps, desc, grupos = C.resolver_reposts(madura, rp["caracteres"], rp["similitud"], rp["minimo_caracteres"])
    r["n_maduros"] = len(madura)
    r["n_grupos_repost"] = len(grupos)
    r["n_descartados_repost"] = len(desc)
    r["grupos_repost"] = grupos.sort_values("vistas_mejor_version", ascending=False)
    log(f"maduros={len(madura)}  grupos de repost={len(grupos)}  copias descartadas={len(desc)}")

    # 3c. mínimo de vistas
    lim = cfg["limpieza"]
    minimo = lim["minimo_vistas"]
    if minimo is None:
        minimo = float(reps["views"].quantile(lim["minimo_vistas_percentil"] / 100))
    r["minimo_vistas"] = minimo
    limpio = reps[reps["views"] >= minimo].copy()
    r["n_bajo_minimo"] = len(reps) - len(limpio)
    r["n_limpio"] = len(limpio)
    r["descartados"] = pd.concat([
        desc.assign(motivo="repost (otra versión con más vistas)"),
        reps[reps["views"] < minimo].assign(motivo=f"menos de {minimo:,.0f} vistas"),
    ])
    log(f"mínimo de vistas={minimo:,.0f}  bajo mínimo={r['n_bajo_minimo']}  set limpio={len(limpio)}")

    # 4-6. señales, puntaje, etiquetas, porqué
    sig = C.calcular_senales(limpio, cfg, limpio["mediana_ventana_cuenta"])
    sig = C.calcular_puntaje(sig, cfg)
    sig = C.marcar_ventas(sig, cfg["ventas"])                                       # A
    sig = C.marcar_numero(sig, cfg["numero_primera_frase"]["max_palabras"])          # C
    sig = sig.sort_values("puntaje", ascending=False).reset_index(drop=True)
    sig.insert(0, "posicion", range(1, len(sig) + 1))
    r["ranking"] = sig
    r["n_sin_duracion"] = int(sig["duration_s"].isna().sum())

    # 7. rasgos
    rc = cfg["rasgos"]
    sig_txt = sig.assign(vende=sig["vende"].map({True: "sí", False: "no"}))
    r["rasgos"] = C.tabla_rasgos(sig_txt, rc["columnas"] + rc["calculados"], rc["top_fraccion"], rc["minimo_n"])
    r["efectos"] = {c: C.efecto_rasgo(sig_txt, c) for c in rc["calculados"]}          # C: con puntaje ajustado, no vistas
    r["n_vende"] = int(sig["vende"].sum())

    # 8. temas
    tabla, d = C.tabla_temas(sig, cfg)
    r["temas"] = tabla
    r["d_temas"] = d
    r["umbral_top20"] = float(sig["puntaje"].quantile(1 - cfg["temas"]["top_fraccion"]))
    if len(tabla) >= 2:
        r["prob_gana_1_sobre_2"] = C.margen_bootstrap(d, tabla.loc[0, "tema"], tabla.loc[1, "tema"], cfg)
        r["lectura_margen"] = C.lectura_margen(r["prob_gana_1_sobre_2"], cfg)
        r["diferencia_indice"] = float(tabla.loc[0, "indice"] - tabla.loc[1, "indice"])
    r["perfiles"] = [perfil_tema(row.tema, d, cfg, sig) for row in tabla.head(cfg["temas"]["semillas_cuantos"]).itertuples()]
    return r


def perfil_tema(tema, d, cfg, ranking):
    """Perfil de un tema: sus mejores videos (sin los que venden), temas y hashtags comunes y rasgos dominantes."""
    g = d[d["tema_principal"] == tema].sort_values("puntaje", ascending=False)
    g_nv = g[~g["vende"]]                                   # A: los que venden no son modelo a copiar
    mitad = g[g["puntaje"] >= g["puntaje"].median()]
    sec = C.mas_comunes(g["temas_secundarios"], 8)
    tags = C.mas_comunes(g["hashtags"], 8)
    dom = {}
    for col in ("hook_tipo", "formato", "estructura"):
        v, n, pct = C.dominante(mitad[col])
        dom[col] = {"valor": v, "n": n, "de": int(mitad[col].notna().sum()), "pct": pct}
    mejores = g_nv.head(cfg["temas"]["mejores_videos"])
    genericos = [h for h, _ in C.mas_comunes(d["hashtags"], 3)]  # los 3 hashtags más usados en todo el catálogo
    busq = C.busquedas_sugeridas(
        tema, sec, tags, list(mejores["titulo"]), cfg["tema_en"],
        cfg["temas"]["busquedas"]["minimo"], cfg["temas"]["busquedas"]["maximo"], genericos)
    # B: ángulos = términos sobre-representados en los mejores (mitad de arriba, sin ventas) vs el resto sin ventas
    ac = cfg["angulos"]
    n_mejores = max(int(round(len(g_nv) * ac["mejores_fraccion"])), 1)
    top = g_nv.head(n_mejores)
    resto = ranking[(~ranking["vende"]) & (~ranking["id"].isin(top["id"]))]
    ang = C.calcular_angulos(top, resto, ac["stopwords_extra"], ac["minimo_docs"], ac["unigramas"], ac["bigramas"],
                             minimo_z=ac["minimo_z"])
    busq_ang = C.queries_desde_angulos(ang, ac["plantillas_busqueda"], ac["busquedas_maximo"])
    refs = g_nv.head(ac["referencias_cercania"])             # H: textos para medir cercanía a Andrés
    return {
        "tema": tema, "n": len(g), "n_vende": int(g["vende"].sum()),
        "angulos": ang, "busquedas_angulos": busq_ang, "referencias": refs,
        "temas_secundarios": sec, "hashtags": tags, "dominantes": dom,
        "busquedas": [{"idioma": i, "texto": t} for i, t in busq],
        "mejores_videos": mejores,
    }


def _lista(x):
    return "; ".join(map(str, x)) if isinstance(x, list) else x


def escribir(r, salida, log=print):
    """Escribe en la carpeta de salida las tablas (csv), semillas.json y informe.html."""
    salida = Path(salida)
    salida.mkdir(parents=True, exist_ok=True)
    cfg = r["cfg"]
    rk = r["ranking"].copy()

    cols_senal = C.SENALES
    cols = ["posicion", "id", "titulo", "permalink", "fecha", "views", "reach", "puntaje", "etiqueta", "porque",
            "tema_principal", "temas_secundarios", "hashtags"]
    cols += ["alcance_ajustado", "compartidos", "guardados", "retencion", "gancho", "likes_tasa", "comentarios",
             "comentarios_bruto", "pide_comentar", "vende", "vende_motivo", "numero_primera_frase"]
    cols += [f"p_{k}" for k in cols_senal] + ["calidad", "p_calidad"]
    cols += ["duration_s", "n_versiones", "vistas_peor_version"] + cfg["rasgos"]["columnas"]
    cols += ["quotable", "insights", "cta_literal"]
    out = rk[cols].copy()
    for c in ("temas_secundarios", "hashtags", "insights"):
        out[c] = out[c].apply(_lista)
    out = out.rename(columns={"views": "vistas", "likes_tasa": "likes"})
    out.round(4).to_csv(salida / "ranking.csv", index=False, encoding="utf-8-sig")

    mad = r["en_maduracion"][["id", "titulo", "permalink", "fecha", "dias_desde_post", "views", "reach", "likes",
                              "comments", "saved", "shares", "tema_principal"]].copy()
    mad.rename(columns={"views": "vistas"}).round(2).to_csv(salida / "en_maduracion.csv", index=False, encoding="utf-8-sig")

    r["temas"].round(3).to_csv(salida / "temas.csv", index=False, encoding="utf-8-sig")
    r["rasgos"].round(3).to_csv(salida / "rasgos.csv", index=False, encoding="utf-8-sig")

    g = r["grupos_repost"][["id", "titulo", "permalink", "n_versiones", "vistas_mejor_version", "vistas_peor_version",
                            "prefijo"]]
    g.to_csv(salida / "reposts.csv", index=False, encoding="utf-8-sig")
    ds = r["descartados"][["id", "titulo", "permalink", "views", "motivo", "n_versiones"]]
    ds.to_csv(salida / "descartados.csv", index=False, encoding="utf-8-sig")

    semillas = {
        "mejor_tema": r["perfiles"][0]["tema"] if r["perfiles"] else None,
        "margen": {
            "probabilidad_1_gana_a_2": r.get("prob_gana_1_sobre_2"),
            "lectura": r.get("lectura_margen"),
            "diferencia_indice": r.get("diferencia_indice"),
        },
        "temas": [],
    }
    for pos, p in enumerate(r["perfiles"], start=1):
        fila = r["temas"][r["temas"]["tema"] == p["tema"]].iloc[0]
        semillas["temas"].append({
            "posicion": pos, "tema": p["tema"], "n_videos": p["n"],
            "indice": round(float(fila["indice"]), 2),
            "puntaje_mediano": round(float(fila["puntaje_mediano"]), 2),
            "pct_top20": round(float(fila["pct_top20"]), 1),
            "temas_secundarios": [{"tema": t, "veces": n} for t, n in p["temas_secundarios"]],
            "hashtags": [{"hashtag": t, "veces": n} for t, n in p["hashtags"]],
            "busquedas_sugeridas": p["busquedas"],
            "angulos": p["angulos"],
            "busquedas_angulos": p["busquedas_angulos"],
            "videos_que_venden_excluidos": p["n_vende"],
            "dominantes": p["dominantes"],
            "mejores_videos": [
                {"id": v.id, "permalink": v.permalink, "titulo": v.titulo, "puntaje": round(float(v.puntaje), 1),
                 "etiqueta": v.etiqueta, "vistas": int(v.views), "quotable": v.quotable}
                for v in p["mejores_videos"].itertuples()],
            "referencias_cercania": [
                {"id": v.id, "titulo": v.titulo, "quotable": v.quotable, "insights": list(v.insights)[:3],
                 "puntaje": round(float(v.puntaje), 1)}
                for v in p["referencias"].itertuples()],
        })
    with open(salida / "semillas.json", "w", encoding="utf-8") as f:
        json.dump(semillas, f, ensure_ascii=False, indent=2)

    informe.generar(r, salida / "informe.html")
    log(f"salidas escritas en {salida}")


def main(argv=None):
    """Punto de entrada de la fase 1: lee datos, calcula y escribe la salida. No usa ninguna API."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default=str(RAIZ / "config.yaml"))
    ap.add_argument("--salida", default=None, help="carpeta de salida (por defecto la de config.yaml)")
    ap.add_argument("--incluir-ambiguos", action="store_true", help="incluye aparece_bilbao=ambiguous")
    a = ap.parse_args(argv)
    r = rutas.exigir(fase2=False)          # fase 1: solo hace falta posts.csv, vault y pyyaml/pandas/numpy
    cfg = rutas.aplicar_a_config(cargar_config(a.config), r)
    if a.incluir_ambiguos and "ambiguous" not in cfg["filtro"]["aparece_bilbao"]:
        cfg["filtro"]["aparece_bilbao"].append("ambiguous")
    salida = Path(a.salida) if a.salida else Path(cfg["rutas"]["salida"])
    if not salida.is_absolute():
        salida = RAIZ / salida
    r = preparar(cfg)
    escribir(r, salida)
    if r["perfiles"]:
        print("mejor tema:", r["perfiles"][0]["tema"], "| margen:", r.get("lectura_margen"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
