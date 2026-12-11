# Revisión del repo

Fecha: 2026-12-11. Alcance: ¿qué sobra?, organización, estructura, nombres, duplicación, funciones largas, docstrings, README, tests, configuración y manejo de llaves. No se cambió el comportamiento: antes y después, `salida/semillas.json` y `salida/ranking.csv` dan el mismo hash, y no se corrió ningún análisis ni guion (cero llamadas a Gemini).

Respaldo previo de toda la carpeta: `selector-bilbao_respaldo_20261211.zip` (junto a la carpeta, fuera del repo).

## ¿Todo lo que había en la carpeta es necesario?

| Elemento | ¿Necesario para correr? | Qué se hizo |
|---|---|---|
| Código de fases 1 y 2, `rutas.py`, `correr_todo.py`, `informe_andres.py` | Sí | Se sube |
| `config.yaml`, `fase2/perfil_andres.json`, `fase2/queries.json` | Sí (los lee el código) | Se suben |
| `.env.example`, `config.local.yaml.example`, `requirements.txt` | Sí | Se suben |
| Tests | No para correr; sí para verificar | Se suben |
| `CAMBIOS.md` | No | Pasa a `docs/HISTORIAL.md` con una nota de los nombres nuevos |
| `_explorar_rasgos.py` | No: sus cálculos ya están en el selector | Sigue en el disco, fuera del repo (`.gitignore`) |
| `salida/`, `fase2/estado/` | No: se regeneran | Fuera del repo. De `salida/` se sube solo una muestra en `docs/ejemplos/` |
| `posts.csv`, vault | Sí, pero son datos de 30X | Fuera del repo; el README dice dónde ponerlos |
| `.env`, `config.local.yaml` | Personales | Fuera del repo |
| `__pycache__`, `.pytest_cache` | No | Fuera del repo |

## Hallazgos y qué se hizo

| # | Hallazgo | Acción |
|---|---|---|
| 1 | Raíz mezclaba las dos fases: `selector.py`, `calculo.py`, `vault.py`, `informe.py` junto a `parte2/` | Carpetas `fase1/` y `fase2/`; `parte2` y `informe_parte2.py` pasan a `fase2` e `informe_fase2.py`; `salida/parte2` pasa a `salida/fase2` |
| 2 | La máquina de referentes se pedía como carpeta hermana `../proyecto20x`, sin versión fija | Submódulo `vendor/maquina-referentes-30x` fijado al commit `4984d2c`. `rutas.py` y `config.yaml` lo usan por defecto; la variable `PROYECTO20X_DIR` sigue mandando |
| 3 | Sin documentos de diseño; `CAMBIOS.md` hacía de README, historial y decisiones | README nuevo para el evaluador; `docs/ARQUITECTURA.md`, `docs/DECISIONES.md`, `docs/HISTORIAL.md`; la sección de puntaje de la fase 1 pasa a `fase1/README.md`; `fase2/README.md` con rutas nuevas |
| 4 | Docstrings: de 213 funciones, solo 92 los tienen | Se agregaron a los puntos de entrada (`main`, las 6 etapas del runner, `escribir`, `cargar_config`, `perfil_tema`, el store). Faltan en helpers privados y funciones internas |
| 5 | Llaves | `.env` solo se lee, nunca se imprime; está en `.gitignore`. Se buscaron `AIza`, `gho_`, `ghp_`, `sk-`, `service_role`, JWT y claves privadas en todo lo que se sube: sin coincidencias. Tampoco hay rutas `C:\Users\DANIEL` |
| 6 | Configuración | Orden claro (variable > `config.local.yaml` > `config.yaml`). `config.local.yaml` personal queda fuera. Bien resuelto, sin cambios de fondo |
| 7 | Mensajes de error | `rutas.exigir()` explica en español qué falta y termina con código 2. Bien. Se actualizó el texto que mandaba a clonar `proyecto20x` |

## Lo que se dejó y por qué

| Pendiente | Por qué se dejó |
|---|---|
| Funciones largas: `fase1/informe.generar` (186 líneas), `fase2/informe_fase2.construir` (143), `fase1/selector.preparar` (102), `html_doc` (89), `etapa_analizar` / `etapa_buscar` / `etapa_guiones` (71 a 77) | Partirlas sin cambiar el resultado pide pruebas que hoy no existen para los informes. El riesgo no compensa para esta entrega |
| `sin_tildes` repetida en `calculo.py`, `corridas.py` y `pasos_andres.py` (2 a 3 líneas cada una) | La fase 2 no importa de la fase 1 a propósito. Unificarla crea una dependencia entre fases |
| Los tests agregan rutas con `sys.path.insert` | No hay `pyproject.toml`. Funciona con `python -m pytest tests fase1 fase2`; empaquetar es un cambio mayor |
| Sin cobertura de pruebas para `informe_andres.py`, `correr_todo.py`, las etapas del runner ni las llamadas reales a YouTube y Gemini | Las probaron las corridas reales. Las llamadas reales gastan cuota |
| `docs/HISTORIAL.md` es largo (22 KB) y usa los nombres viejos en el cuerpo | Es un registro. Lleva una nota arriba con la equivalencia |
| El nombre del logger y mensajes siguen en español | Es el idioma del equipo y del evaluador |
| HTML no probado en celular | No se pidió |

## Tests

`python -m pytest tests fase1 fase2 -q`: **61 pasan** (6 en `tests/`, 17 en `fase1/tests/`, 38 en `fase2/tests/`). Sin red.

Comandos de corrida verificados tras reorganizar:

- `python correr_todo.py --solo-fase1`: sale con código 0 y deja `semillas.json` idéntico.
- `python correr_todo.py --sin-fase1 --etapa informe`: sale con código 0 y regenera `salida/andres.html` y `salida/fase2/referentes_andres.html`.

## Repo

https://github.com/dsoracipa/selector-referentes-andres-30x (privado, rama main). Se creó con gh repo create --private; no se invitó a nadie.

## Entrega

Commit subido con el código y los docs: `ee56bc23e161f24083c7b1ed2676d2a196a24df2`. Un segundo commit solo agrega este bloque a REVISION.md. Submódulo fijado a `4984d2cf4df405b58a6f03bfceaa95f9e101fd02`.

El `git push` común falló sin ventana por falta de credenciales de git; se subió con `git -c credential.helper= -c "credential.helper=!gh auth git-credential" push -u origin main` (usa la sesión de `gh`).
