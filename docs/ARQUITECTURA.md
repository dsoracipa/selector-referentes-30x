# Arquitectura

## Piezas

| Pieza | Archivo | Qué hace |
|---|---|---|
| Entrada única | `correr_todo.py` | Revisa requisitos, corre fase 1, fase 2 y el informe único. Avisa si `semillas.json` cambió |
| Rutas y requisitos | `rutas.py` | Resuelve rutas (variable de entorno > `config.local.yaml` > `config.yaml`), carga `.env`, lista lo que falta |
| Fase 1 | `fase1/selector.py` | Orquesta: lee, calcula, escribe `salida/` |
| | `fase1/calculo.py` | Señales, percentiles, reposts, ventas, temas, rasgos, ángulos |
| | `fase1/vault.py` | Lee las notas `.md` de Obsidian con Python (sin MCP, sin API) |
| | `fase1/informe.py` | `informe.html` |
| Fase 2 | `fase2/runner.py` | Las etapas, con estado en `fase2/estado/` |
| | `fase2/pasos_andres.py` | Pasos con Gemini y chequeos de código (jueces, topes, palabras prohibidas) |
| | `fase2/corridas.py` | Lógica pura: tope por corrida, aviso de cuota, plan de búsquedas |
| | `fase2/ranking.py` | Ranking y cercanía |
| | `fase2/store_json.py` | Guarda el cursor de páginas de YouTube en JSON |
| | `fase2/informe_fase2.py` | `referentes_andres.html` y `.json` |
| | `fase2/perfil_andres.json`, `queries.json` | Voz y mundo de Andrés; búsquedas de la corrida 1 |
| Informe único | `informe_andres.py` | `salida/andres.html` |
| Máquina de referentes | `vendor/maquina-referentes-30x` | Submódulo fijado al commit `4984d2c`. No se modifica |

## Qué se usa de la máquina de referentes

| Paso | Archivo propio | Usa de `vendor/.../app` |
|---|---|---|
| Búsqueda y filtro de Shorts | `runner.py` (`etapa_buscar`), `corridas.py`, `store_json.py` | `youtube_source.YouTubeSource`, `queries.FixedQueryPlanner`, `viral_filter.ThresholdViralFilter`, `metrics`, `models` |
| Juez de nicho | `pasos_andres.py` (`NicheJudgeAndres`) | `gemini_client.GeminiClient`, `llm_steps._load_json`, `models.Candidate` |
| Analizador de video | `pasos_andres.py` (`AnalizadorAndres`) | `llm_steps.GeminiVideoAnalyzer` (subclase), `vocab`, `models.VideoAnalysis` |
| Molde y términos | `pasos_andres.py` (`ExtractorMolde`) | `llm_steps._load_json` |
| Guionista | `pasos_andres.py` (`ScriptWriterAndres`) | `models.Script`, `vocab`, `llm_steps` |
| Juez de guion | `pasos_andres.py` (`ScriptJudgeAndres`, `aplicar_topes`) | `gemini_client.GeminiQuotaExhausted` |
| Cercanía | `ranking.py`, `runner.py` (`etapa_cercania`) | `gemini_client.GeminiClient` (embeddings) |
| Ranking | `ranking.py` | `metrics.compute_metrics` |

No se usa su Supabase ni su panel Streamlit: el estado vive en JSON.

## Datos

| Carpeta | Contenido | ¿En el repo? |
|---|---|---|
| `salida/` | Resultado de la fase 1 y los informes | No (se regenera) |
| `fase2/estado/` | Estado que permite reanudar (candidatos, análisis, guiones, corridas) | No |
| `docs/ejemplos/` | Muestra de `andres.html` y `referentes_andres.html` | Sí |

## Contrato entre fases

La fase 1 escribe `salida/semillas.json` (mejor tema, margen, mejores videos sin ventas, ángulos, búsquedas, textos de referencia). La fase 2 solo lee ese archivo; no importa código de la fase 1.
