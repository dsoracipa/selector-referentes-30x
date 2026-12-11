"""Un solo comando: fase 1 (selector) -> fase 2 (máquina de referentes) -> informe único para Andrés.

    python correr_todo.py                 # todo, en orden
    python correr_todo.py --solo-fase1    # solo el selector (sin red, sin costo)
    python correr_todo.py --sin-fase1     # solo la fase 2 y el informe, con los datos ya calculados
    python correr_todo.py --max-analizar 2 --busquedas 4     # lo que sobra se pasa al runner de la fase 2

Qué hace, en orden:
  0. Revisa que existan proyecto20x\\app, posts.csv, el vault y las llaves. Si falta algo, lo dice en español y sale.
  1. Fase 1: selector.py regenera salida\\ (ranking, temas, semillas.json con los ángulos). No usa ninguna API.
  2. Fase 2: fase2\\runner.py (etapa todo): busca Shorts nuevos, analiza, extrae moldes, mide cercanía, escribe y juzga
     los guiones que faltan, y arma su informe. Reanuda: lo que ya está hecho no se vuelve a pagar.
  3. Escribe salida\\andres.html (el informe único).

Si la fase 1 no cambió los datos (semillas.json idéntico) lo dice y la fase 2 sigue donde iba. Si cambiaron los ángulos,
la fase 2 rehace los guiones (cambió lo que los inspira) y lo avisa.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import subprocess
import sys
import time
from pathlib import Path

import rutas

RAIZ = Path(__file__).resolve().parent


def huella(p: Path) -> str | None:
    """Hash corto (sha1) del archivo, o None si no existe. Sirve para saber si la fase 1 cambió semillas.json."""
    return hashlib.sha1(p.read_bytes()).hexdigest()[:12] if p.exists() else None


def correr(cmd: list[str], cwd: Path) -> int:
    """Corre un proceso mostrando su salida (sin las líneas de ruido HTTP) y devuelve su código."""
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1", "GIT_TERMINAL_PROMPT": "0"}
    p = subprocess.Popen(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                         errors="replace")
    assert p.stdout is not None
    for linea in p.stdout:
        if "HTTP Request" in linea or "Gemini rate-limit" in linea:
            continue
        print(linea.rstrip())
    return p.wait()


def main() -> int:
    """Revisa requisitos, corre la fase 1, luego la fase 2 y arma salida/andres.html. Devuelve el código de salida."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--solo-fase1", action="store_true", help="solo el selector (no revisa llaves ni proyecto20x)")
    ap.add_argument("--sin-fase1", action="store_true", help="salta el selector y usa salida\\ ya calculada")
    a, resto = ap.parse_known_args()
    inicio = time.time()

    r = rutas.exigir(fase2=not a.solo_fase1)          # P4: si falta algo, lo dice y sale (código 2)
    print(f"Rutas: proyecto20x = {r['proyecto']}\n       posts.csv = {r['posts_csv']}\n       vault = {r['vault_videos']}\n"
          f"       .env = {r['env_file'] or '(variables de entorno)'}\n       salida = {r['salida']}\n")
    sem = r["salida"] / "semillas.json"

    if not a.sin_fase1:
        antes = huella(sem)
        print("== Fase 1: selector (sin APIs) ==")
        if correr([sys.executable, str(RAIZ / "fase1" / "selector.py")], RAIZ) != 0:
            print("La fase 1 falló; no sigo con la fase 2. Revisa el mensaje de arriba.", file=sys.stderr)
            return 1
        despues = huella(sem)
        if antes is None:
            print(f"Fase 1: primera vez, semillas.json nuevo ({despues}).\n")
        elif antes == despues:
            print(f"Fase 1: los datos no cambiaron (semillas.json idéntico, {despues}). La fase 2 sigue donde iba.\n")
        else:
            print(f"Fase 1: los datos cambiaron (semillas.json {antes} -> {despues}). Si cambiaron los ángulos, la fase 2 "
                  "rehace los guiones.\n")
    if a.solo_fase1:
        return 0

    print("== Fase 2: máquina de referentes (YouTube + Gemini) ==")
    if correr([sys.executable, str(RAIZ / "fase2" / "runner.py"), "--etapa", "todo", *resto], RAIZ / "fase2") != 0:
        print("La fase 2 terminó con error. Lo ya hecho quedó guardado: vuelve a correr el mismo comando para seguir.",
              file=sys.stderr)
        return 1

    print("\n== Informe único ==")
    import informe_andres
    print("Escrito:", informe_andres.generar(r))
    print(f"\nListo en {time.time() - inicio:.0f} s. Abre {r['salida'] / 'andres.html'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
