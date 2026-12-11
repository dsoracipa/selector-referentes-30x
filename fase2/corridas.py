"""Lógica pura (sin red, sin Gemini) para que la parte 2 sea REPRODUCIBLE: cada corrida trae lo nuevo.

- aviso de cuota con fecha (la cuota diaria de Gemini se renueva a medianoche del Pacífico)
- tope de análisis POR CORRIDA, solo sobre videos no analizados antes
- búsquedas que crecen solas: ángulos + tags de los Shorts que pasaron el nicho, sin repetir, y continuación de
  las páginas guardadas en estado_busqueda.json
"""
from __future__ import annotations

import json
import re
import unicodedata
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Iterable, Optional

REGIONES = ("CO", "MX", "AR", "CL", "PE")
TAGS_GENERICOS = {"shorts", "short", "youtubeshorts", "youtube", "viral", "fyp", "trending", "trend", "foryou",
                  "foryoupage", "explore", "reels", "tiktok", "video", "videos", "subscribe", "like", "follow",
                  "motivation", "motivacion", "fypシ", "shortvideo", "shortsfeed", "ytshorts", "shortsvideo"}


def sin_tildes(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", str(t or "")) if not unicodedata.combining(c))


def clave(q: str) -> str:
    return " ".join(sin_tildes(q).lower().split())


# ---------- aviso de cuota con fecha ----------
def hoy_cuota(ahora: Optional[datetime] = None) -> str:
    """Fecha (YYYY-MM-DD) del día de cuota: la cuota gratis de Gemini se renueva a medianoche del Pacífico.
    shortcut: se usa UTC-8 fijo (horario estándar); en horario de verano el cambio ocurre 1 h antes de lo real."""
    ahora = ahora or datetime.now(timezone.utc)
    return (ahora.astimezone(timezone(timedelta(hours=-8)))).date().isoformat()


def marcar_cuota(ruta: Path, modelos: Iterable[str], ahora: Optional[datetime] = None) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps({"fecha": hoy_cuota(ahora), "modelos": sorted(modelos),
                                "cuando": (ahora or datetime.now(timezone.utc)).isoformat(timespec="seconds")},
                               ensure_ascii=False, indent=1), encoding="utf-8")


def cuota_vigente(ruta: Path, ahora: Optional[datetime] = None) -> bool:
    """True solo si el aviso es de HOY. Un aviso de un día anterior (o sin fecha) se ignora y se borra:
    la cuota diaria ya se renovó."""
    if not ruta.exists():
        return False
    try:
        d = json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    if d.get("fecha") == hoy_cuota(ahora):
        return True
    try:
        ruta.unlink()
    except OSError:
        pass
    return False


# ---------- tope de análisis por corrida ----------
def elegir_para_analizar(candidatos: list, ya_analizados: set, nuevos_de_la_corrida: set, orden_previo: Callable[[list], list],
                         max_por_corrida: int, max_por_canal: int = 2, preferir: Optional[Callable] = None) -> list:
    """Los Shorts a analizar AHORA: solo los no analizados antes, hasta `max_por_corrida` (tope POR CORRIDA, no en total)
    y como mucho `max_por_canal` por canal. `candidatos`: objetos con video_id y channel_id que ya pasaron viral y nicho.

    Orden: primero los que cumplen `preferir` (p. ej. Shorts en español, que Andrés puede adaptar mejor), y dentro de
    cada grupo los de esta corrida antes que los de corridas anteriores; luego `orden_previo` (métricas del video)."""
    preferir = preferir or (lambda c: False)
    pendientes = [c for c in candidatos if c.video_id not in ya_analizados]
    grupos = [[c for c in pendientes if preferir(c) == pref and (c.video_id in nuevos_de_la_corrida) == nuevo]
              for pref in (True, False) for nuevo in (True, False)]
    out, por_canal = [], Counter()
    for c in [x for g in grupos for x in orden_previo(g)]:
        if len(out) >= max_por_corrida:
            break
        if por_canal[c.channel_id] >= max_por_canal:
            continue
        por_canal[c.channel_id] += 1
        out.append(c)
    return out


# ---------- búsquedas que crecen solas ----------
def tags_de_snippet(snippet: dict) -> list[str]:
    """Tags del video + hashtags del título y la descripción, en minúsculas y sin repetir."""
    tags = [str(t) for t in snippet.get("tags") or []]
    txt = f"{snippet.get('title', '')} {snippet.get('description', '')}"
    tags += re.findall(r"#([\wáéíóúñü]+)", txt, re.I)
    out, vistos = [], set()
    for t in tags:
        t = " ".join(t.lower().split())
        if t and t not in vistos:
            vistos.add(t)
            out.append(t)
    return out


def tag_util(t: str) -> bool:
    k = clave(t)
    return (4 <= len(k) <= 40 and k not in TAGS_GENERICOS and not k.isdigit()
            and sum(ch.isalpha() for ch in k) >= 0.7 * len(k.replace(" ", "")) and "shorts" not in k)


def es_espanol(texto: str) -> bool:
    ws = set(re.findall(r"[a-záéíóúñü]+", (texto or "").lower()))
    return bool(re.search(r"[áéíóúñ]", texto or "")) or bool(ws & {"cómo", "como", "para", "tu", "qué", "con", "los", "las", "del",
                                                                  "que", "una", "negociación", "comunicación", "liderazgo"})


def queries_de_tags(tags_por_video: dict[str, list[str]], maximo: int = 30,
                     canales: Optional[dict[str, str]] = None) -> list[str]:
    """Búsquedas armadas con los tags de los Shorts que pasaron el nicho: los más repetidos primero y, a igual
    frecuencia, los que están en español. Un tag de una sola palabra se completa con 'comunicación'."""
    canales = canales or {}

    def es_nombre_del_canal(vid: str, tag: str) -> bool:
        """Un tag que es el nombre del canal (o parte) no sirve para buscar el tema."""
        palabras_canal = [w for w in clave(canales.get(vid, "")).split() if len(w) >= 4]
        compacto = clave(tag).replace(" ", "")
        return any(w in compacto for w in palabras_canal)      # "vinh giang", "vinhgiang", "askvinh" para el canal Vinh Giang

    c = Counter(t for vid, tags in tags_por_video.items() for t in set(tags)
                if tag_util(t) and not es_nombre_del_canal(vid, t))
    orden = sorted(c, key=lambda t: (not es_espanol(t), -c[t], t))      # español primero; luego los más repetidos
    qs = []
    for t in orden:
        if len(t.split()) >= 2:
            q = t
        else:
            sufijo = "comunicación" if es_espanol(t) else "communication"
            q = t if sufijo in clave(t) else f"{t} {sufijo}"
        if q not in qs:
            qs.append(q)
        if len(qs) >= maximo:
            break
    return qs


def combos_angulos(angulos: dict, plantillas: list[str]) -> list[str]:
    """Todas las combinaciones ángulo x plantilla, en español y sin repetir (una plantilla a la vez: primero todos los
    ángulos con la primera, luego con la segunda...). Un unigrama ya cubierto por un par de palabras no se repite.
    Así las búsquedas del tema no se acaban en la primera corrida."""
    terminos, usadas = [], set()
    for x in [*angulos.get("bigramas", []), *angulos.get("unigramas", [])]:
        palabras = set(clave(x["termino"]).split())
        if palabras <= usadas:
            continue
        usadas |= palabras
        terminos.append(x["termino"])
    return [p.format(a=t) for p in plantillas for t in terminos]


def plan_busquedas(estado: dict[str, str], pool: list[str], usadas: set[str], max_busquedas: int,
                   idx_region: int = 0, regiones: tuple[str, ...] = REGIONES) -> list[tuple[Optional[str], str, Optional[str]]]:
    """Las búsquedas de esta corrida como (región | None, query, pageToken | None).

    1) Primero las queries del `pool` que NUNCA se usaron (sin repetir, comparadas sin tildes ni mayúsculas), rotando las
       regiones (con 10 búsquedas salen 2 por región).
    2) Si faltan, continúa las páginas guardadas en el estado (`yt_page::...` con un nextPageToken pendiente), las de
       región primero. Las páginas ya agotadas ('' ) no se repiten.
    """
    plan: list[tuple[Optional[str], str, Optional[str]]] = []
    vistos = set()
    for q in pool:
        k = clave(q)
        if k in usadas or k in vistos:
            continue
        vistos.add(k)
        plan.append((regiones[(idx_region + len(plan)) % len(regiones)], q, None))
        if len(plan) >= max_busquedas:
            return plan
    pendientes = []
    for key, token in sorted(estado.items()):
        if not key.startswith("yt_page::") or not token:
            continue
        partes = key.split("::", 2)[1:]
        region, q = (partes[0], partes[1]) if len(partes) == 2 and partes[0] in regiones else (None, partes[-1])
        pendientes.append((0 if region else 1, not es_espanol(q), region, q, token))
    for _, _, region, q, token in sorted(pendientes, key=lambda p: p[:2]):
        plan.append((region, q, token))
        if len(plan) >= max_busquedas:
            break
    return plan


def clave_pagina(region: Optional[str], query: str) -> str:
    return f"yt_page::{region}::{query}" if region else f"yt_page::{query}"
