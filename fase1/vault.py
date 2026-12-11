"""Lee las notas del vault de Obsidian (solo lectura) y devuelve un DataFrame por id."""
import re
from pathlib import Path

import pandas as pd
import yaml

FRONT = re.compile(r"\A---\s*\n(.*?)\n---\s*\n(.*)\Z", re.S)
H1 = re.compile(r"^#\s+(.+?)\s*$", re.M)
HASHTAGS = re.compile(r"\*\*Hashtags del caption\*\*:\s*(.*)")
INSIGHTS = re.compile(r"^## Insights\s*\n(.*?)(?=^## |\Z)", re.S | re.M)
QUOTABLE = re.compile(r"^## Quotable\s*\n(.*?)(?=^## |\Z)", re.S | re.M)
CTA = re.compile(r"\*\*CTA literal\*\*:\s*\"?(.*?)\"?\s*$", re.M)


def _lista(valor):
    if valor is None:
        return []
    if isinstance(valor, list):
        return [str(x) for x in valor]
    return [str(valor)]


def parsear_nota(texto):
    """Devuelve dict con los campos de una nota, o None si no tiene frontmatter válido."""
    m = FRONT.match(texto.replace("\r\n", "\n"))
    if not m:
        return None
    fm = yaml.safe_load(m.group(1)) or {}
    cuerpo = m.group(2)
    if "id" not in fm:
        return None
    nota = {k: v for k, v in fm.items()}
    nota["id"] = str(fm["id"])
    nota["temas_secundarios"] = _lista(fm.get("temas_secundarios"))
    h = H1.search(cuerpo)
    nota["titulo"] = h.group(1).strip() if h else ""
    h = HASHTAGS.search(cuerpo)
    tags = []
    if h and "sin hashtags" not in h.group(1):
        tags = [t.lower() for t in re.findall(r"#([\wáéíóúñü]+)", h.group(1), re.I)]
    nota["hashtags"] = tags
    i = INSIGHTS.search(cuerpo)
    nota["insights"] = [
        ln.lstrip("- ").strip() for ln in (i.group(1).splitlines() if i else []) if ln.strip().startswith("-")
    ]
    q = QUOTABLE.search(cuerpo)
    nota["quotable"] = " ".join(ln.lstrip("> ").strip() for ln in q.group(1).splitlines() if ln.strip()) if q else ""
    c = CTA.search(cuerpo)
    nota["cta_literal"] = c.group(1).strip() if c else ""
    return nota


def leer_vault(carpeta_videos, columnas_rasgos):
    """Lee todas las notas .md. Devuelve (DataFrame, lista de archivos con error)."""
    filas, errores = [], []
    for ruta in sorted(Path(carpeta_videos).rglob("*.md")):
        try:
            nota = parsear_nota(ruta.read_text(encoding="utf-8"))
        except Exception as e:  # nota con YAML roto: se informa y se sigue
            errores.append(f"{ruta.name}: {e}")
            continue
        if nota is None:
            errores.append(f"{ruta.name}: sin frontmatter con id")
            continue
        fila = {
            "id": nota["id"],
            "titulo": nota["titulo"],
            "duration_s": pd.to_numeric(nota.get("duration_s"), errors="coerce"),
            "tema_principal": nota.get("tema_principal") or "",
            "temas_secundarios": nota["temas_secundarios"],
            "hashtags": nota["hashtags"],
            "insights": nota["insights"],
            "quotable": nota["quotable"],
            "cta_literal": nota["cta_literal"],
        }
        for c in columnas_rasgos:
            v = nota.get(c)
            fila[c] = str(v) if v not in (None, "") else None
        filas.append(fila)
    df = pd.DataFrame(filas)
    if len(df):
        df = df.drop_duplicates("id", keep="last")
    return df, errores
