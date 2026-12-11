# Selector de videos y referentes para @andresbilbao

Repo privado para la evaluación técnica de 30X. Los datos de entrada son de uso interno de 30X y **no están en el repo**.

## Qué problema resuelve

30X quiere saber qué contenido de @andresbilbao funciona y qué hacer con eso. El repo responde dos preguntas:

| # | Objetivo | Cómo se cumple | Resultado |
|---|---|---|---|
| 1 | Cuáles son los mejores videos de Andrés y su mejor tema | **Fase 1**, solo código (pandas): puntúa 450 videos con 7 señales, aparta los que venden, elige el tema y saca sus ángulos | `salida/ranking.csv`, `salida/semillas.json`, `salida/informe.html` |
| 2 | Qué Shorts virales de otros canales imitar y cómo adaptarlos | **Fase 2**: busca Shorts en YouTube sobre esos ángulos, los analiza con Gemini y escribe un guion que *transpone* el Short al mundo de Andrés | `salida/fase2/referentes_andres.html` / `.json` |

Los dos objetivos se juntan en un informe único: `salida/andres.html`. Hay una muestra en [`docs/ejemplos/`](docs/ejemplos/).

## Flujo

```
posts.csv + vault Obsidian
        |
        v
 FASE 1  fase1/selector.py        (código, sin APIs)
   ranking -> quita ventas -> mejor tema -> ángulos
        |  salida/semillas.json
        v
 FASE 2  fase2/runner.py          (usa vendor/maquina-referentes-30x)
   1 buscar (YouTube) -> 2 filtro viral -> 3 juez de nicho (Gemini)
   -> 4 analizar (Gemini) -> 5 moldes (Gemini) -> 6 cercanía (embeddings)
   -> 7 guiones + juez (Gemini + código) -> 8 ranking (código)
        |
        v
 informe_andres.py  ->  salida/andres.html
```

## Qué hace el código y qué hace Gemini

| Paso | Quién | Qué hace |
|---|---|---|
| Leer datos y vault | Código | `fase1/vault.py` lee las notas `.md`; `fase1/selector.py` las une al CSV |
| Puntuar videos, quitar reposts y ventas, elegir tema, ángulos | Código | `fase1/calculo.py`. Sin IA, sin red |
| Buscar Shorts | Código + YouTube Data API | 10 búsquedas por corrida, 5 regiones |
| Filtro viral | Código | 500.000 vistas y 30.000 likes. Los umbrales no se bajan |
| Juez de nicho por título | Gemini | Dice si el título encaja con el mundo de Andrés |
| Análisis del video | Gemini (ve el video de YouTube) | Gancho, estructura, rasgos |
| Molde y términos del original | Gemini | Molde abstracto y 5 a 10 palabras que no deben pasar al guion |
| Cercanía a Andrés | Gemini embeddings + código | Coseno contra sus mejores videos |
| Guion | Gemini | Transpone el Short a la voz de Andrés (`fase2/perfil_andres.json`) |
| Bloqueos y topes de nota | Código | Palabras prohibidas, traducción, CTA que vende, duración 30 a 60 s |
| Juez del guion | Gemini | Pone nota y dice si es traducción |
| Ranking final y recomendado | Código | 70 % métricas y receta, 30 % cercanía |
| Informes HTML | Código | `informe_andres.py`, `fase1/informe.py`, `fase2/informe_fase2.py` |

Más detalle: [`docs/ARQUITECTURA.md`](docs/ARQUITECTURA.md) y [`docs/DECISIONES.md`](docs/DECISIONES.md).

## Estructura

```
correr_todo.py        un solo comando: fase 1 -> fase 2 -> informe
rutas.py              dónde está cada dato; revisa requisitos y dice qué falta
informe_andres.py     informe único
config.yaml           pesos, reglas y rutas por defecto
fase1/                selector (selector, calculo, vault, informe) + tests
fase2/                runner de referentes (runner, pasos_andres, corridas, ranking, informe_fase2, store_json) + tests
vendor/               submódulo git: maquina-referentes-30x fijada al commit 4984d2c
docs/                 ARQUITECTURA, DECISIONES, HISTORIAL, REVISION, ejemplos/
tests/                tests de rutas
```

## Instalar y correr en otro PC

Necesitas Python 3.12 y git.

```
git clone --recurse-submodules <url-de-este-repo> selector-referentes-andres-30x
cd selector-referentes-andres-30x
pip install -r requirements.txt
```

Datos de 30X (se piden al dueño; no están en el repo). Por defecto se esperan como carpetas hermanas del repo:

- `../bilbao-hackathon/bilbao-hackathon/posts.csv`
- `../bilbao-vault-publico/andresbilbao-contenido/videos/*.md`

Si están en otro lado, usa variables de entorno `BILBAO_POSTS_CSV` y `BILBAO_VAULT_VIDEOS`, o copia `config.local.yaml.example` a `config.local.yaml`. Orden: variable de entorno, luego `config.local.yaml`, luego `config.yaml`. La máquina de referentes se toma de `vendor/` (o de `PROYECTO20X_DIR`).

Llaves (gratis): copia `.env.example` a `.env` y completa `GEMINI_API_KEY` ([AI Studio](https://aistudio.google.com/apikey)) y `YOUTUBE_API_KEY` (YouTube Data API v3 en Google Cloud). Nunca se imprimen ni se suben.

```
python correr_todo.py                   # todo
python correr_todo.py --solo-fase1      # solo el selector: sin red, sin llaves, sin costo
python correr_todo.py --sin-fase1 --etapa informe   # rehace los informes con lo ya calculado, sin llamadas
python -m pytest tests fase1 fase2 -q   # 61 tests, sin red
```

Si falta algo (paquete, dato, llave), `correr_todo.py` lo dice en español con el arreglo y termina con código 2.

Cada corrida de la fase 2 retoma desde `fase2/estado/` y no repite llamadas. Una corrida usa unas 1.000 unidades de YouTube (de 10.000 al día) y 27 a 54 llamadas a Gemini, con tope duro de 90 (`--tope-gemini`).

## Resultados de la última corrida

Cifras leídas de `salida/` y `fase2/estado/` (corrida 6 de la fase 2).

**Fase 1**

| Dato | Valor |
|---|---|
| Notas del vault unidas al CSV | 749 de 853 |
| Videos en el set limpio | 450 |
| Grupos de reposts | 55 |
| Videos aún en maduración (menos de 14 días) | 80 |
| Mejor tema | comunicación-y-persuasión, índice 57,3 (segundo: crecimiento-personal, 54,8) |
| Margen entre el #1 y el #2 | chico: el #1 gana en 60,5 % de los remuestreos |

**Fase 2**

| Dato | Valor |
|---|---|
| Shorts candidatos guardados | 1.131 |
| Shorts analizados con Gemini | 25 |
| Guiones escritos | 16 (notas de 5 a 10; 15 con nota 7 o más) |
| Referentes en el ranking | 18 |
| Recomendado | "Smart Phrases That Instantly Raise Your Status" (Super Minds Unlocked), 12,4 M de vistas, guion con nota 9, no es traducción |
| Umbrales virales | 500.000 vistas y 30.000 likes, sin bajarlos |

## Límites

- El tema #1 gana por poco. Con 41 videos en el tema, el orden puede cambiar con más datos.
- Solo se analizó un número chico de Shorts (cuota gratis de Gemini). Un buen viral puede haber quedado fuera.
- El filtro de nicho previo usa el título: un título engañoso puede dejar fuera un buen referente.
- Las palabras prohibidas de cada original las propone Gemini. Si se le pasa una, el código no la ve; por eso el juez revisa la transcripción.
- Los jueces son modelos: pueden ser blandos. La nota es una guía, no una prueba.
- Vistas y likes cambian cada día.
- Los informes HTML no se probaron en pantalla de celular.
- Probado en Windows. La suite de tests no cubre las llamadas reales a YouTube ni a Gemini.
