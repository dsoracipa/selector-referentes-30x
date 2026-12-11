# Fase 2: referentes de YouTube con guion transpuesto para Andrés Bilbao

Corre la "máquina de referentes" de `vendor/maquina-referentes-30x/app` (sin modificarla y sin Supabase) con el perfil de Andrés. Datos de uso interno de 30X.

## Un solo comando

Desde la raíz del repo: `python correr_todo.py` (fase 1 + fase 2 + `salida\andres.html`).
Solo la fase 2: desde `fase2`, `python runner.py` (= `--etapa todo`). Cada corrida trae al menos lo que haya de nuevo y **no repite** lo ya hecho.

## Qué hace cada corrida (etapa `todo`)

| # | Etapa | Quién lo hace | Qué usa | De dónde salen los datos |
|---|---|---|---|---|
| 1 | `buscar` | código + YouTube | `YouTubeSource` (búsqueda, hidratar, Short ≤ 180 s) | Búsquedas nuevas: ángulos de `semillas.json` y tags de los Shorts que pasaron el nicho, sin repetir; si no quedan, la página siguiente guardada en `estado\estado_busqueda.json`. 10 búsquedas, 2 por región (CO, MX, AR, CL, PE) |
| 2 | filtro viral | código | `ThresholdViralFilter` ≥ 500.000 vistas y ≥ 30.000 likes (no se bajan) | `candidatos.json` |
| 3 | juez de nicho (título) | Gemini lite, 25 títulos por llamada | `perfil_andres.json` | Virales sin juzgar |
| 4 | `analizar` | Gemini lite con el video de YouTube | `GeminiVideoAnalyzer` (subclase con el vocabulario de rasgos del vault de Andrés) | Hasta `--max-analizar` (4) Shorts **por corrida**, solo no analizados antes, los nuevos primero, máx. 2 por canal |
| 5 | `moldes` | Gemini lite | molde abstracto + 5-10 términos del mundo del original, en español | Análisis |
| 6 | `cercania` | Gemini embeddings (1 llamada) + código | `gemini-embedding-001`; coseno medio con los 3 videos más parecidos entre los mejores del tema de Andrés | `semillas.json` (`referencias_cercania`) |
| 7 | `guiones` | Gemini lite (guion) + Gemini 3.8-flash (juez) + código | guionista que transpone, juez con la transcripción del original | Solo los que faltan, o todos si cambió el prompt, el perfil o los ángulos |
| 8 | `informe` | código | ranking: 70 % (métricas + receta) + 30 % cercanía | `referentes_andres.html` / `.json` |

Bloqueos y topes en código (el modelo no los puede saltar): palabras del mundo original en el guion (bloquea y reescribe, hasta 3 intentos; si no se
logra, el guion no se entrega), `es_traduccion = sí` (nota máx. 4), problema de código (nota máx. 3: CTA que no es de seguir, venta de un programa,
copia del original, duración fuera de 30-60 s, palabras rioplatenses, beat sin ángulo). El recomendado es el primero del ranking con nota ≥ 7,
`es_traduccion = no` y sin palabras prohibidas; el informe muestra además el **mejor nuevo de esta corrida**.

## Archivos

- `runner.py`: las etapas. `corridas.py`: lógica pura (tope por corrida, aviso de cuota con fecha, plan de búsquedas). `pasos_andres.py`: pasos con IA y
  chequeos de código. `ranking.py`: ranking y cercanía. `informe_fase2.py`: HTML/JSON. `store_json.py`: cursor de páginas de YouTube.
- `perfil_andres.json`: voz (caleño, voseo con tuteo, no rioplatense), su mundo, qué puede grabar, CTA permitido, vocabulario de rasgos.
- `queries.json`: las 15 búsquedas de la corrida 1 (cuentan como usadas).
- `estado\`: todo lo que permite reanudar (`candidatos`, `analisis`, `moldes`, `guiones`, `cercania`, `corridas`, `historial_corridas`, ...).

## Etapas sueltas y opciones

```
python runner.py --etapa buscar|analizar|moldes|cercania|guiones|informe
python runner.py --max-analizar 4 --busquedas 10 --max-guiones 12 --tope-gemini 90 --min-views 500000 --min-likes 30000
```

`--max-analizar` es un tope **por corrida**, no en total. Un análisis que falla 2 veces no se vuelve a intentar.

## Cuota

- YouTube: cada `search.list` cuesta 100 unidades (límite diario 10.000): 10 búsquedas por corrida.
- Gemini (gratis): freno propio de 12 llamadas por minuto, 3 a la vez, tope de 90 por corrida. Cada reintento por 429 o 503 cuenta como llamada.
- Si la cuota **diaria** de Gemini se agota, el runner para limpio y escribe `estado\cuota_agotada.json` con la fecha (día del Pacífico). Las
  etapas con Gemini se omiten ese día; **al día siguiente el aviso se ignora y se borra solo**.
- El juez usa `gemini-3.8-flash` y, si falla o se agota, vuelve a `gemini-3.5-flash-lite` y lo anota en el informe.

## Tests

```
python -m pytest fase2/tests -q
```
