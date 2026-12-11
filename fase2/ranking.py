"""Ranking de referentes. SOLO código: ninguna cifra la inventa un modelo.

puntaje = 0.7 * (0.5 * promedio de percentiles (views_per_day, like_rate, x_canal)
                 + 0.5 * encaje con la receta (0 a 1))
        + 0.3 * percentil de la cercanía a Andrés (coseno de embeddings contra sus mejores videos del tema)

Si ningún referente tiene cercanía (no se pudo calcular), se usa la fórmula vieja 50 % métricas + 50 % receta.

Receta (hallazgos de Daniel sobre los posts de Andrés), 5 puntos de 1 cada uno:
  1. número en el gancho (primera frase o título empieza con/trae un número)
  2. estructura de lista o checklist
  3. gancho de promesa o negación de mito (lista numerada, mito, error común, tutorial)
  4. audiencia general: tono educativo/divulgativo y no solo para "fundadores"
  5. no vende y el CTA es seguir o ninguno (nunca comentar palabra)

Los rasgos del análisis pueden venir con el vocabulario de Andrés (vault: hook_tipo, estructura, tono, cta_tipo)
o con el vocabulario viejo (tipo_gancho, estructura, tono, tipo_cta); aquí se leen los dos.
"""
from __future__ import annotations

import re
from typing import Any, Optional, Sequence

import numpy as np

PESO_CERCANIA = 0.30
_NUM_RE = re.compile(r"(^|\W)(dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|"
                     r"two|three|four|five|six|seven|eight|nine|ten)(\W|$)", re.IGNORECASE)
_DIGIT_RE = re.compile(r"\d")
# vocabulario viejo
GANCHOS_PROMESA_O_MITO = {"lista_numerada", "mito_vs_realidad", "error_comun", "tutorial"}
TONOS_DIVULGATIVOS = {"educativo", "inspiracional"}
CTA_OK = {"seguir", "ninguno", "silencio"}
# vocabulario de Andrés (vault)
HOOKS_PROMESA_O_MITO = {"promesa", "negación-de-mito", "enumeración-primera-persona", "enumeración-de-comportamientos"}
ESTRUCTURAS_LISTA = {"lista", "lista-de-tips", "checklist-de-comportamientos", "enumeración",
                     "enumeración-de-comportamientos"}
TONOS_DIVULGATIVOS_ANDRES = {"divulgativo-profundo", "reflexivo"}
RECETA_LABELS = {
    "numero_en_gancho": "número en el gancho",
    "lista_o_checklist": "lista o checklist",
    "promesa_o_mito": "gancho de promesa o negación de mito",
    "audiencia_general": "audiencia general, tono divulgativo",
    "no_vende": "no vende y CTA seguir o ninguno",
}


def numero_en_gancho(hook: str, title: str) -> bool:
    """Dígito en el gancho o en el título. Palabras-número solo cuentan al inicio del gancho."""
    if _DIGIT_RE.search(hook or "") or _DIGIT_RE.search(title or ""):
        return True
    primera = re.split(r"[.!?:]", (hook or "").strip().lstrip("¡¿ "), maxsplit=1)[0]
    return bool(_NUM_RE.search(" ".join(primera.split()[:6])))


def encaje_receta(analysis: dict[str, Any], title: str, vende: Optional[bool]) -> dict[str, bool]:
    r = analysis.get("rasgos") or {}
    cta = r.get("cta_tipo") or r.get("tipo_cta")
    gancho_viejo = r.get("tipo_gancho")
    return {
        "numero_en_gancho": numero_en_gancho(analysis.get("hook", ""), title),
        "lista_o_checklist": (r.get("estructura") in ESTRUCTURAS_LISTA or gancho_viejo == "lista_numerada"),
        "promesa_o_mito": gancho_viejo in GANCHOS_PROMESA_O_MITO or r.get("hook_tipo") in HOOKS_PROMESA_O_MITO,
        "audiencia_general": (r.get("tono") in TONOS_DIVULGATIVOS | TONOS_DIVULGATIVOS_ANDRES
                              or r.get("audiencia") == "general"),
        "no_vende": (vende is False) and cta in CTA_OK,
    }


_ES = {"el", "la", "los", "las", "de", "del", "que", "y", "en", "un", "una", "para", "con", "tu", "te", "se", "por",
       "como", "cómo", "más", "mas", "es", "lo", "al", "su", "qué", "cuando", "cuándo", "tus", "nunca", "sin", "tiene", "hay"}
_EN = {"the", "a", "an", "and", "of", "to", "in", "is", "you", "your", "how", "what", "why", "for", "with", "this", "that",
       "it", "on", "are", "be", "do", "don't", "never", "when", "they", "make", "will", "can", "i", "my", "if"}


def idioma_titulo(titulo: str) -> str:
    """'es', 'en' o '?': cuenta palabras funcionales de cada idioma en el título (heurística, sin modelo)."""
    ws = re.findall(r"[\wáéíóúñü']+", (titulo or "").lower())
    es, en = sum(w in _ES for w in ws), sum(w in _EN for w in ws)
    if re.search(r"[áéíóúñ¿¡]", (titulo or "").lower()) and es >= en:
        return "es"
    return "es" if es > en else "en" if en > es else "?"


def _percentiles(values: list[Optional[float]]) -> list[float]:
    """Percentil de cada valor dentro de la lista (None = 0). Con un solo valor, 1.0."""
    xs = [v for v in values if v is not None]
    out = []
    for v in values:
        if v is None or not xs:
            out.append(0.0)
        elif len(xs) == 1:
            out.append(1.0)
        else:
            out.append(sum(1 for x in xs if x < v) / (len(xs) - 1))
    return out


# ---------- cercanía a Andrés (H) ----------
def coseno(a: Sequence[float], b: Sequence[float]) -> float:
    x, y = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    d = float(np.linalg.norm(x) * np.linalg.norm(y))
    return float(x @ y / d) if d > 0 else 0.0


def cercania(vec: Sequence[float], referencias: Sequence[Sequence[float]], k: int = 3) -> Optional[float]:
    """Promedio de los k cosenos más altos entre el Short y los mejores videos del tema de Andrés.

    None si no hay referencias. Con menos de k referencias se promedian todas."""
    if not len(referencias):
        return None
    cos = sorted((coseno(vec, r) for r in referencias), reverse=True)[:k]
    return float(sum(cos) / len(cos))


def rank(items: list[dict]) -> list[dict]:
    """items: [{metricas:{views_per_day,like_rate,x_canal}, receta:{...}, cercania: float | None}].

    Devuelve ordenado de mayor a menor, con 'puntaje', 'puntaje_metricas', 'puntaje_receta',
    'puntaje_cercania' (percentil 0-1 o None) y 'posicion'."""
    cols = ("views_per_day", "like_rate", "x_canal")
    pct = {c: _percentiles([it["metricas"].get(c) for it in items]) for c in cols}
    con_cercania = any(it.get("cercania") is not None for it in items)
    pct_cerc = _percentiles([it.get("cercania") for it in items]) if con_cercania else [None] * len(items)
    for i, it in enumerate(items):
        pm = sum(pct[c][i] for c in cols) / len(cols)
        pr = sum(1 for v in it["receta"].values() if v) / len(RECETA_LABELS)
        base = 0.5 * pm + 0.5 * pr
        it["puntaje_metricas"] = round(pm, 3)
        it["puntaje_receta"] = round(pr, 3)
        it["puntaje_cercania"] = None if pct_cerc[i] is None else round(pct_cerc[i], 3)
        it["puntaje"] = round((1 - PESO_CERCANIA) * base + PESO_CERCANIA * pct_cerc[i], 3) if con_cercania else round(base, 3)
    ordenados = sorted(
        items,
        key=lambda it: (it["puntaje"], it["metricas"].get("views_per_day") or 0),
        reverse=True,
    )
    for pos, it in enumerate(ordenados, 1):
        it["posicion"] = pos
    return ordenados
