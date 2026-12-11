"""Rutas del proyecto y revisión de requisitos. Sin rutas personales: todo es relativo a esta carpeta o configurable.

Cómo se decide cada ruta (gana la primera que exista):
  1. variable de entorno
  2. config.local.yaml  (sección `rutas:`; es personal, no se comparte)
  3. config.yaml        (sección `rutas:`; valores por defecto relativos a esta carpeta)

  proyecto      PROYECTO20X_DIR        carpeta del repo maquina-referentes-30x (la que tiene app\\). Por defecto: el submódulo vendor/maquina-referentes-30x
  posts.csv     BILBAO_POSTS_CSV
  vault         BILBAO_VAULT_VIDEOS    carpeta con las notas .md de los videos
  .env          BILBAO_ENV_FILE        (opcional) si no: .env en esta carpeta y luego el de proyecto20x
  salida        BILBAO_SALIDA          (opcional)

Una ruta relativa se cuenta desde esta carpeta (selector-bilbao), no desde donde se lanza el comando.
"""
from __future__ import annotations

import importlib
import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
LLAVES = ("GEMINI_API_KEY", "YOUTUBE_API_KEY")
VARS = {"proyecto": "PROYECTO20X_DIR", "posts_csv": "BILBAO_POSTS_CSV", "vault_videos": "BILBAO_VAULT_VIDEOS",
        "env_file": "BILBAO_ENV_FILE", "salida": "BILBAO_SALIDA"}
DEFECTO = {"proyecto": "vendor/maquina-referentes-30x", "posts_csv": "../bilbao-hackathon/bilbao-hackathon/posts.csv",
           "vault_videos": "../bilbao-vault-publico/andresbilbao-contenido/videos", "salida": "salida"}


def _yaml(ruta: Path) -> dict:
    if not ruta.exists():
        return {}
    try:
        import yaml
    except ImportError:          # verificar() avisa que falta pyyaml; mientras tanto se usan los valores por defecto
        return {}
    return (yaml.safe_load(ruta.read_text(encoding="utf-8")) or {}).get("rutas") or {}


def _abs(valor, base: Path = RAIZ) -> Path:
    p = Path(os.path.expandvars(os.path.expanduser(str(valor))))
    return p if p.is_absolute() else (base / p).resolve()


def cargar(env: dict | None = None) -> dict[str, Path | None]:
    """Las rutas resueltas: proyecto, posts_csv, vault_videos, salida y env_file (None si no hay)."""
    env = os.environ if env is None else env
    base = {**DEFECTO, **_yaml(RAIZ / "config.yaml"), **_yaml(RAIZ / "config.local.yaml")}
    out: dict[str, Path | None] = {}
    for k in ("proyecto", "posts_csv", "vault_videos", "salida"):
        out[k] = _abs(env.get(VARS[k]) or base[k])
    explicito = env.get(VARS["env_file"]) or base.get("env_file")
    candidatos = [_abs(explicito)] if explicito else [RAIZ / ".env", out["proyecto"] / ".env"]
    out["env_files"] = [c for c in candidatos if c.exists()]          # el primero manda; los otros solo completan lo que falte
    out["env_file"] = out["env_files"][0] if out["env_files"] else None
    return out


def cargar_llaves(r: dict) -> None:
    """Lee el .env elegido en el entorno de este proceso (nunca imprime valores). No pisa lo ya definido."""
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    for f in r.get("env_files", []):
        load_dotenv(f, override=False)


PAQUETES = {"yaml": "pyyaml", "pandas": "pandas", "numpy": "numpy", "dotenv": "python-dotenv", "tenacity": "tenacity",
            "isodate": "isodate", "google.genai": "google-genai", "googleapiclient": "google-api-python-client"}


def verificar(r: dict | None = None, fase2: bool = True) -> list[str]:
    """Lista de problemas en español, cada uno con cómo arreglarlo. Lista vacía = todo listo. No lanza excepciones."""
    r = r or cargar()
    p: list[str] = []
    faltan = []
    for mod, pip in PAQUETES.items():
        if not fase2 and mod not in ("yaml", "pandas", "numpy"):
            continue                       # la fase 1 solo usa pyyaml, pandas y numpy
        try:
            importlib.import_module(mod)
        except Exception:  # noqa: BLE001
            faltan.append(pip)
    if faltan:
        p.append(f"Faltan paquetes de Python ({', '.join(faltan)}). Arreglo: pip install -r requirements.txt "
                 f"(con el Python que vas a usar: {sys.executable}).")
    if not (r["posts_csv"] and r["posts_csv"].is_file()):
        p.append(f"No encuentro posts.csv en {r['posts_csv']}. Arreglo: copia el dataset del hackathon (dato interno) ahí, "
                 f"o apunta a él con la variable {VARS['posts_csv']} o con `rutas: posts_csv:` en config.local.yaml.")
    v = r["vault_videos"]
    if not (v and v.is_dir() and any(v.rglob("*.md"))):
        p.append(f"No encuentro las notas del vault (.md) en {v}. Arreglo: copia bilbao-vault-publico (dato interno) y apunta "
                 f"a su carpeta de videos con la variable {VARS['vault_videos']} o con `rutas: vault_videos:` en config.local.yaml.")
    if fase2:
        pr = r["proyecto"]
        if not (pr and (pr / "app" / "youtube_source.py").is_file()):
            p.append(f"No encuentro la máquina de referentes (proyecto20x) en {pr}: falta la carpeta app\\. Arreglo: "
                     "git submodule update --init (trae la máquina fijada en vendor/, el commit que dice el README), o apunta a ella con la variable {VARS['proyecto']} o `rutas: proyecto:` "
                     "en config.local.yaml.")
        cargar_llaves(r)
        sin = [k for k in LLAVES if not os.environ.get(k)]
        if sin:
            donde = r["env_file"] or (RAIZ / ".env")
            p.append(f"Faltan las llaves {', '.join(sin)}. Arreglo: copia .env.example a .env en {RAIZ}, escribe ahí tus llaves "
                     f"(GEMINI_API_KEY en aistudio.google.com/apikey; YOUTUBE_API_KEY en console.cloud.google.com con "
                     f"YouTube Data API v3 activada). Hoy se busca el .env en: {donde}.")
    return p


def exigir(fase2: bool = True) -> dict:
    """Devuelve las rutas o, si falta algo, imprime los problemas en español y termina con código 2 (sin traceback)."""
    r = cargar()
    problemas = verificar(r, fase2)
    if problemas:
        print("No puedo arrancar todavía. Esto es lo que falta:\n", file=sys.stderr)
        for i, t in enumerate(problemas, 1):
            print(f"  {i}. {t}\n", file=sys.stderr)
        sys.exit(2)
    return r


def aplicar_a_config(cfg: dict, r: dict | None = None) -> dict:
    """Pone las rutas resueltas dentro del dict de config.yaml (para selector.py)."""
    r = r or cargar()
    cfg.setdefault("rutas", {})
    cfg["rutas"].update({"posts_csv": str(r["posts_csv"]), "vault_videos": str(r["vault_videos"]), "salida": str(r["salida"])})
    return cfg
