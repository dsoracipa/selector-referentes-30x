> Nota: este historial se escribió antes de reorganizar el repo. Hoy parte2\ se llama ase2\, informe_parte2.py es ase2\informe_fase2.py, el selector está en ase1\ y proyecto20x es el submódulo endor/maquina-referentes-30x. Los pasos de limpieza y los comandos de abajo se conservan como se escribieron.

# CAMBIOS: selector y parte 2 de Bilbao (transponer, no traducir)

Carpeta: `selector-bilbao`. Fecha de las corridas: 2026-12-10/11. Todo en esta carpeta; no se tocó `proyecto20x` ni su Supabase, no hubo `git push`
ni se subió nada a internet. Las cifras de este archivo salen de `parte2\estado\historial_corridas.json`, `referentes_andres.json`, `guiones.json` y de
los tests.

## 1. Qué se borró (limpieza)

- `parte2\__pycache__`, `parte2\tests\__pycache__` y los `__pycache__` que reaparecieron al correr tests.
- `parte2\estado\analizar.out`, `guiones.out`, `guiones2.out` (vacíos) y `analizar.log`, `guiones.log`, `guiones2.log`.
- No se borró `_explorar_rasgos.py` (es del dueño), ni `candidatos.json`, `analisis.json`, `estado_busqueda.json` ni el resto del estado.
  Los 4 guiones de la ronda 1 (los que traducían) quedaron **archivados** en `parte2\estado\guiones_v1.json`, no borrados.

## 2. Qué cambió

### Fase 1 (sin IA)

| Id | Cambio | Archivo |
|---|---|---|
| A | Columnas `vende` y `vende_motivo` en `ranking.csv` (programa, CTA de comentar/DM/link, objetivo, enfoque, formato anuncio, «Comenta X y…», «Aplica a…»). Los que venden quedan fuera de `mejores_videos`. | `calculo.py` (`marcar_ventas`), `selector.py`, `config.yaml` (`ventas`) |
| B | Ángulos del mejor tema: términos y pares de palabras de título, caption e insights con mayor z de log-odds en la mitad de arriba del tema (sin ventas) frente al resto del catálogo que no vende. Van a `semillas.json` (`angulos`, `busquedas_angulos`, `referencias_cercania`). | `calculo.py` (`calcular_angulos`, `queries_desde_angulos`), `selector.py`, `config.yaml` (`angulos`) |
| C | Rasgo `numero_primera_frase` y rasgo `vende`, medidos con puntaje, alcance ajustado y compartidos (no vistas brutas). | `calculo.py` (`marcar_numero`, `efecto_rasgo`, `tabla_rasgos`), `informe.py` |

### Fase 2

| Id | Cambio | Archivo |
|---|---|---|
| D | El guionista **transpone**: solo ve el molde (tipo de gancho, estructura, nº de puntos, por qué funcionó), nunca la transcripción; cada beat trae `angulo` y `situacion`. | `pasos_andres.py` (`ScriptWriterAndres`) |
| E | Gemini extrae 5-10 términos concretos del original, ya en español, y un molde abstracto. El código bloquea y reescribe (hasta 3 intentos) si el guion usa alguno; si no lo logra, el guion no se entrega. | `pasos_andres.py` (`ExtractorMolde`, `terminos_presentes`), `runner.py` (`etapa_moldes`, `etapa_guiones`) |
| F | El juez recibe la transcripción del original y responde `es_traduccion`; si es `true` el código topa la nota en 4 y fuerza reescritura. Si el guion usa una palabra prohibida, es traducción por definición (tope 3). | `pasos_andres.py` (`ScriptJudgeAndres`, `aplicar_topes`) |
| G | Juez con `gemini-3.8-flash`; si falla o se agota la cuota, vuelve a `gemini-3.5-flash-lite` y lo anota. El cliente marca agotado solo ese modelo. | `pasos_andres.py` (`ThrottledGemini`, `ScriptJudgeAndres._generar`) |
| H | «Cercanía a Andrés»: embeddings `gemini-embedding-001` (1 llamada) y coseno medio con los 3 videos más parecidos entre los 10 mejores del tema; pesa 30 % del puntaje. | `ranking.py`, `runner.py` (`etapa_cercania`) |
| I | Búsquedas nuevas en español desde los ángulos, 10 por corrida (2 por región CO, MX, AR, CL, PE). | `runner.py` (`etapa_buscar`), `corridas.py` (`plan_busquedas`) |
| J | El análisis nuevo usa el vocabulario de rasgos del vault de Andrés (`hook_tipo`, `estructura`, `tono`, `enfoque`, `audiencia`, `cta_tipo`, `emotividad`), no el de gimnasio. Los 8 análisis viejos se reusaron y el ranking lee los dos vocabularios. | `pasos_andres.py` (`AnalizadorAndres`), `perfil_andres.json`, `ranking.py` |
| K | `perfil_andres.json`: caleño, voseo con tuteo, no rioplatense; el juez lo sabe, el código detecta marcadores rioplatenses y quita del comentario del juez las frases que lo llamen rioplatense. | `perfil_andres.json`, `pasos_andres.py` |

### Reproducibilidad (mensaje 2)

| Pedido | Cambio | Archivo |
|---|---|---|
| Tope por corrida | `--max-analizar 4` por corrida, solo sobre videos no analizados antes (los nuevos primero, máx. 2 por canal); un análisis que falla 2 veces no se reintenta. | `runner.py`, `corridas.py` (`elegir_para_analizar`) |
| Aviso de cuota con fecha | `cuota_agotada.json` guarda el día del Pacífico; un aviso de un día anterior (o sin fecha) se ignora y se borra. | `corridas.py` (`marcar_cuota`, `cuota_vigente`) |
| Búsquedas que crecen | `busquedas_angulos` + tags/hashtags de los Shorts que pasaron el nicho (sin el nombre del canal), sin repetir; si no quedan, sigue la página guardada en `estado_busqueda.json`. 10 búsquedas por corrida. | `corridas.py`, `runner.py` |
| Guiones solo los que faltan | Cada guion guarda la huella (prompt del guionista y del juez, perfil, ángulos); solo se rehacen todos si cambia. | `runner.py` (`version_guion`) |
| Informe | Cada referente trae la corrida en que entró, «nuevo en esta corrida», el recomendado (el mejor de todos) y el **mejor nuevo**. | `informe_parte2.py` |
| Un comando | `python runner.py` (etapa `todo`), documentado en `parte2\README.md`. | `runner.py` |

### Una solución para Andrés (mensaje 3)

| Pedido | Cambio | Archivo |
|---|---|---|
| A1 | `python correr_todo.py`: revisa requisitos, fase 1 (dice si `semillas.json` cambió), fase 2 y el informe único. Sin cambios en los datos no repite gasto. | `correr_todo.py` |
| A2 | `salida\andres.html`: tema y margen, mejores videos sin ventas, receta, ángulos, referentes con guion, recomendado, mejor nuevo, historial. | `informe_andres.py` |
| A3 | Cierre solo de seguir o sin CTA; el código marca como problema (tope 3) un CTA que no sea de seguir o que venda un programa, y el juez lo revisa. | `pasos_andres.py` (`cta_valido`, `vende_en_el_guion`) |
| A4 | Tabla de abajo. | este archivo |

### Correrlo en otro PC (mensaje 4)

| Pedido | Cambio | Archivo |
|---|---|---|
| P1 | Rutas por variable de entorno > `config.local.yaml` > `config.yaml` (relativas: `..\proyecto20x`, `..\bilbao-hackathon\...`, `..\bilbao-vault-publico\...`). Cero rutas personales en el código; mi ruta de `proyecto20x` está solo en `config.local.yaml` (personal, en `.gitignore`). | `rutas.py`, `config.yaml`, `config.local.yaml.example`, `selector.py`, `runner.py` |
| P2 | `.env.example` con `GEMINI_API_KEY` y `YOUTUBE_API_KEY`; el `.env` se busca en `selector-bilbao` y luego en `proyecto20x`. No pide Supabase. | `.env.example`, `rutas.py` |
| P3 | `requirements.txt` y sección «Correrlo en otro PC» en el README (commit de `proyecto20x` `4984d2cf4df405b58a6f03bfceaa95f9e101fd02`, que está en `origin/main`). | `requirements.txt`, `README.md` |
| P4 | Al arrancar se revisa proyecto20x\app, posts.csv, vault y llaves; si falta algo lo dice en español con el arreglo, sin traceback, y sale con código 2. | `rutas.py` (`verificar`, `exigir`) |
| P5 | Prueba de estado vacío: ver sección 6. | |

## 3. Qué archivo hace cada paso y qué usa de `proyecto20x\app`

| Paso | Archivo | Quién | Qué usa de `proyecto20x\app` |
|---|---|---|---|
| Búsqueda y filtro de Shorts | `runner.py` (`etapa_buscar`), `corridas.py`, `store_json.py` | código + YouTube | `youtube_source.YouTubeSource` (`_search`, `_hydrate`), `queries.FixedQueryPlanner`, `viral_filter.ThresholdViralFilter`, `metrics`, `models` |
| Juez de nicho (título y con análisis) | `pasos_andres.py` (`NicheJudgeAndres`) | Gemini lite | `gemini_client.GeminiClient` (reintentos), `llm_steps._load_json`, `models.Candidate` |
| Analizador del video | `pasos_andres.py` (`AnalizadorAndres`) | Gemini lite con la URL del video | `llm_steps.GeminiVideoAnalyzer` (subclase), `vocab` (formato), `models.VideoAnalysis` |
| Extractor de molde y términos | `pasos_andres.py` (`ExtractorMolde`, `terminos_presentes`) | Gemini lite + código | `llm_steps._load_json` |
| Guionista | `pasos_andres.py` (`ScriptWriterAndres`) | Gemini lite | `models.Script`, `vocab.normalizar_formato_guion`, `llm_steps.cambia_formato_sin_explicar` |
| Juez de guion | `pasos_andres.py` (`ScriptJudgeAndres`, `aplicar_topes`) | Gemini 3.8-flash (respaldo lite) + topes en código | `gemini_client.GeminiQuotaExhausted`, `llm_steps._load_json` |
| Cercanía | `ranking.py` (`cercania`), `runner.py` (`etapa_cercania`) | Gemini embeddings + código | `gemini_client.GeminiClient` (modelo de embedding) |
| Ranking | `ranking.py` | código | `metrics.compute_metrics` |
| Informe | `informe_parte2.py`, `informe_andres.py` | código | `viral_filter`, `metrics`, `models` |

`proyecto20x` no se modificó (`git status` solo muestra archivos que ya estaban sin seguimiento).

## 4. La nueva corrida

**Corrida 2 (principal)**, por etapas con el mismo código. Reusó los 338 candidatos y los 8 análisis de la corrida 1.
Corridas **3 y 4**: la «segunda vez» pedida, con el comando único `python correr_todo.py`. Corridas **5 y 6**: dos más con el mismo comando, después de priorizar los Shorts en español (ver abajo).

| Corrida | Fecha (UTC) | Búsquedas YouTube | Shorts nuevos | Virales nuevos | de ellos en español | Pasan nicho (título) | Analizados | Guiones nuevos | Aprobados (nota ≥ 7) | Llamadas Gemini |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 2026-12-10 23:55 | 19 | 338 | 100 | — | — | 8 | 4 | — | — |
| 2 | 2026-12-11 05:44 | 10 | 222 | 2 | 2 | 1 | 3 | 6 | 6 | 54 |
| 3 | 2026-12-11 05:48 | 10 | 123 | 102 | 4 | 71 | 4 | 4 | 4 | 34 |
| 4 | 2026-12-11 05:52 | 10 | 100 | 44 | 2 | 36 | 4 | 2 | 1 | 33 |
| 5 | 2026-12-11 06:02 | 10 | 136 | 68 | 2 | 39 | 3 | 3 | 3 | 27 |
| 6 | 2026-12-11 06:05 | 10 | 212 | 23 | 19 | 11 | 3 | 1 | 1 | 27 |

La corrida 1 (la original) está reconstruida con lo que quedó guardado; sus guiones traducían. Umbrales virales **sin bajar**: 500.000 vistas y 30.000 likes.

Llamadas a Gemini por uso | por modelo:
- Corrida 2: nicho_titulo 1, analisis 4, nicho_post 3, molde 14, embeddings 1, guion 22, juez 9 | gemini-3.5-flash-lite 44, gemini-embedding-001 1, gemini-3.8-flash 9
- Corrida 3: nicho_titulo 6, analisis 4, nicho_post 4, molde 4, embeddings 1, guion 9, juez 6 | gemini-3.5-flash-lite 27, gemini-embedding-001 1, gemini-3.8-flash 6
- Corrida 4: nicho_titulo 2, analisis 4, nicho_post 4, molde 3, embeddings 1, guion 13, juez 6 | gemini-3.5-flash-lite 26, gemini-embedding-001 1, gemini-3.8-flash 6
- Corrida 5: nicho_titulo 3, analisis 4, nicho_post 3, molde 3, embeddings 1, guion 8, juez 5 | gemini-3.5-flash-lite 24, gemini-embedding-001 1, gemini-3.8-flash 2
- Corrida 6: nicho_titulo 3, analisis 6, nicho_post 3, molde 7, embeddings 1, guion 4, juez 3 | gemini-3.5-flash-lite 25, gemini-embedding-001 1, gemini-3.8-flash 1

Acumulado desde la corrida 1: 69 búsquedas de YouTube (≈ 6,900 unidades) y 340 llamadas a Gemini.

**Modelo del juez:** `gemini-3.8-flash` puso la nota de 12 guiones y `gemini-3.5-flash-lite` (respaldo automático cuando se agotó la cuota diaria de 3.8) la de 4.
El respaldo se probó de verdad en la corrida 5 y quedó anotado en cada guion afectado (p42r0JX5xu0, mKQn_0U_d3E, 8AFLy163QlM, 9Cazm3GYk-A).

**Prueba de la segunda vez (corridas 3 y 4, con `python correr_todo.py`): ninguna dio 0.** La corrida 3 trajo 123 Shorts nuevos, 102 virales nuevos, analizó 4 y escribió 4 guiones nuevos
(4 aprobados); la corrida 4 trajo 100 Shorts nuevos, 44 virales nuevos, analizó 4 y escribió 2 guiones nuevos (1 aprobado; el otro sacó 5).
Los análisis salen de los virales que pasaron el nicho por título y aún no se analizaron (la reserva sigue siendo grande: ver el embudo), así que cada corrida con cuota trae al menos 1 Short viral con guion.

**Hallazgo y arreglo (corridas 3 y 4 → 5):** en las corridas 3 y 4 había virales nuevos con título en español que pasaron el nicho (3 de 4 y 2 de 2) y casi ninguno se analizó (0 en la corrida 3; en la 4 el único era en realidad francés): el tope de 4 lo llenaban Shorts en inglés
con mejores métricas. Se cambió el orden: **primero los Shorts en español**, y dentro de cada idioma los de la corrida actual (`elegir_para_analizar(preferir=...)`, con test). También se ampliaron las búsquedas
(combinaciones ángulo × plantilla en español antes de los tags, y los tags en español antes que los demás).

**Corrida 6 y la cuota:** la corrida 6 llegó con 23 virales nuevos (19 con título en español, 8 pasaron el nicho por título), analizó 3 (más 1 con análisis vacío), escribió 1 guion y entonces **se agotó la cuota diaria de
Gemini** (también la de lite). El runner paró limpio, escribió `estado\cuota_agotada.json` con fecha `2026-12-10` (día del Pacífico), armó los informes con lo que había y los 2 referentes analizados sin guion
(MAWC8PHnEBI, Zdq3Z_1mJ_k) esperan: en cuanto cambie el día del Pacífico el aviso caduca solo y `python correr_todo.py` los escribe. Causa medida, no se bajó ningún umbral.
Embudo acumulado hoy: 1.131 candidatos → 339 virales → 249 pasan nicho (título) → 25 analizados → 18 pasan nicho tras el análisis → 16 con guion → 15 aprobados.

## 5. Recomendado y guiones

**Recomendado (el mejor de todos): [8 Smart Phrases That Instantly Raise Your Status #stoicism #psychology  #motivation](https://www.youtube.com/watch?v=SUCWqb4OcBI)** · 12.382.594 vistas · entró en la corrida 3.
Puntaje 0,80 de 1: 46.757 vistas por día, 3,8 % de likes por vista y 43,1 x las vistas sobre los suscriptores del canal. Cercanía a Andrés (coseno medio con sus 3 videos más parecidos del tema): 0,819, percentil 71 entre los referentes; los más parecidos: «Tres frases para que te respeten más.», «Top down communication, como enseñan en McKinsey.». Cumple 5 de 5 puntos de la receta de Andrés: número en el gancho, lista o checklist, gancho de promesa o negación de mito, audiencia general, tono divulgativo, no vende y CTA seguir o ninguno. Su guion sacó 9 de 10 (juez gemini-3.8-flash), es_traduccion = no, y no usa ninguna de las 7 palabras del mundo del original. Es el primero con guion aprobado entre 18 referentes que pasaron todos los filtros.

**Mejor nuevo de esta corrida (corrida 6): [Cómo responder a los CUMPLIDOS 🧐](https://www.youtube.com/watch?v=9Cazm3GYk-A)**, nota 9, es_traduccion no.

Cada guion (ninguno contiene las palabras prohibidas de su original, comprobado con el mismo código (`terminos_presentes`); ninguno trae marcadores rioplatenses ni CTA que no sea de seguir):

| # | Short | Entró en | Nota | es_traduccion | Intentos (notas) | Gancho del guion | Cierre |
|---|---|---|---|---|---|---|---|
| 1 | [8 Smart Phrases That Instantly Raise Your Status](https://www.youtube.com/watch?v=SUCWqb4OcBI) | corrida 3 | 9 | no | 1 (9) | Cuando alguien en la reunión te interrumpe, la mayoría responde con una disculpa o cediendo la  | guardá este video y seguinos |
| 2 | [Sigma Male Communication Skills To Learn 🗿🔱 / Sa](https://www.youtube.com/watch?v=hBoNMyjQSHE) | corrida 2 | 8 | no | 1 (8) | 3 habilidades directivas que obligatoriamente debes dominar si querés que tu equipo te respete  | Guardá este video y seguinos. |
| 3 | [TOP 5 things to improve your communication skill](https://www.youtube.com/watch?v=-8xrWyS3CJw) | corrida 4 | 9 | no | 1 (9) | Cinco cosas que yo haría si quisiera mejorar mis reuniones de trabajo rápido. | Y antes de que te cuente la última, guardá es |
| 4 | [3 Steps To Quickly Improve Your Communication Sk](https://www.youtube.com/watch?v=759ltCNvZNM) | corrida 3 | 7 | no | 2 (4>7) | Hola. O vení, ¿vos querés ser un experto negociando tu salario con tu jefe? ¿Cuáles son los tre | Y antes de que te cuente cómo cerrar la reuni |
| 5 | [Do this for 1 minute and you’ll have better arti](https://www.youtube.com/watch?v=MEFeBENw8Bc) | corrida 3 | 9 | no | 2 (6>9) | Mi equipo me pregunta todo el tiempo, Andrés, ¿cómo hago para que un cliente difícil me tome en | Guardá este video y seguinos. |
| 6 | [Cómo responder a los CUMPLIDOS 🧐](https://www.youtube.com/watch?v=9Cazm3GYk-A) | corrida 6 | 9 | no | 1 (9) | ¿Cómo reaccionar ante una oferta salarial inesperada? Muchas personas no sabemos gestionarla y  | Y antes de que te siente a negociar de nuevo, |
| 7 | [The public speaking rule of 3  #publicspeaking #](https://www.youtube.com/watch?v=_DVMMY_PuvE) | corrida 4 | 5 | no | 3 (3>5>3) | Porque quería ser el cofundador que lidera la reunión. | Y antes de que te cuente otra, guardá este vi |
| 8 | [How to respond when the car dealer asks you thes](https://www.youtube.com/watch?v=K8HmP3QB_WE) | corrida 1 | 9 | no | 1 (9) | 5 preguntas o trampas de tu jefe que nunca debes responder de frente. | guardá este video y seguinos |
| 9 | [7 Communication Tips to Attract People 🌟 #shorts](https://www.youtube.com/watch?v=9Jv0hAF0Hcc) | corrida 1 | 7 | no | 2 (4>7) | Querer proyectar seguridad en una reunión con inversionistas. ¿Qué hacés para que tu equipo con | Y antes de que te cuente la última, guardá es |
| 10 | [“2 Smart Psychology Tricks to Influence Anyone💀/](https://www.youtube.com/watch?v=xub3H-0LnGI) | corrida 1 | 8 | no | 1 (8) | Un inversionista manipula tus decisiones usando dos tácticas ocultas; la segunda es la más extr | guardá este video y seguinos |
| 11 | [El papa León XIV pide cuidar el lenguaje en las ](https://www.youtube.com/watch?v=MAWC8PHnEBI) | corrida 6 | — | — | sin guion (cuota agotada) | — | — |
| 12 | [Psychological Hand Trick to Make Anyone Agree Wi](https://www.youtube.com/watch?v=EV_ewfdViKM) | corrida 2 | 8 | no | 1 (8) | Hay un truco secreto que enseñan en las altas ligas corporativas, pero te pido que lo uses con  | Guardá este video y seguinos. |
| 13 | [Sushmita Sen’s Posture Secrets for Powerful Comm](https://www.youtube.com/watch?v=GUoy2pCcL8s) | corrida 3 | 8 | no | 1 (8) | Cuando tu mandíbula está apretada, tu posición está a la defensiva, ¿verdad? | guardá este video y seguinos porque esta camb |
| 14 | [How To Get A Higher Salary 101](https://www.youtube.com/watch?v=8_gzeOS8u0E) | corrida 1 | 7 | no | 2 (6>7) | POV: acabas de recibir una contraoferta mezquina de tu inversionista. ¡¿QUÉ?! ¡Tengo 5 reglas p | guardá este video y seguinos |
| 15 | [Luciano Mellera canzando un posible pasivo-agres](https://www.youtube.com/watch?v=p42r0JX5xu0) | corrida 5 | 9 | no | 1 (9) | Mira qué rápido detectó en esa reunión a un posible cofundador inseguro de su posición. | guardá este video y seguinos |
| 16 | [Que importante es el lenguaje corporal](https://www.youtube.com/watch?v=Zdq3Z_1mJ_k) | corrida 6 | — | — | sin guion (cuota agotada) | — | — |
| 17 | [Comunicación asertiva de Mike hacia Harvey #refl](https://www.youtube.com/watch?v=8AFLy163QlM) | corrida 5 | 9 | no | 1 (9) | Te di un solo trabajo en el cierre de ese trimestre y terminaste arruinando toda la negociación | guardá este video y seguinos |
| 18 | [¿Cómo Negociar Correctamente? 🤝🏻 #Dinero #Finanz](https://www.youtube.com/watch?v=mKQn_0U_d3E) | corrida 5 | 10 | no | 2 (6>10) | Jefe, ¿me subís el sueldo este mes? | Guardá este video y seguinos. |

**El caso CarEdge** ([K8HmP3QB_WE](https://www.youtube.com/watch?v=K8HmP3QB_WE)): antes (ronda 1) el guion decía «¿Tenés algo para entregar como parte de pago?» y «¿de contado o financiado?» y el juez lite le puso 8.
Ahora las situaciones de los beats son: reunión uno a uno con el jefe evaluando rendimiento; el jefe pregunta por qué no se cumplió una meta; el jefe cuestiona tu carga de trabajo o tus tiempos; el jefe pide tu opinión sobre una decisión tomada por la junta; el jefe presiona sobre un error en un informe; el jefe pregunta sobre tu proyección salarial o futuro en la empresa. Palabras prohibidas que el código verificó ausentes: concesionario, carros, coches, autos, presupuesto mensual, precio fuera de la puerta, parte de pago, financiamiento, comprar un auto.
Nota 9, es_traduccion no, juez gemini-3.8-flash.

**Shorts en español en el ranking:** 6 de 18 (el idioma se estima por el título, con palabras funcionales; es una heurística). En la corrida 2 hubo 2 virales nuevos en español:
uno no pasó el nicho por título y el análisis del otro (K2MdDOKykN4) devolvió vacío. Si no aparece ningún viral en español, se mantienen los de inglés ya transpuestos; los umbrales virales no se bajaron.

## 6. Prueba de estado vacío (P5)

Copia de `selector-bilbao` en una carpeta temporal **sin** `salida\`, `parte2\estado\` ni `config.local.yaml`, con las rutas por variables de entorno
(`PROYECTO20X_DIR`, `BILBAO_POSTS_CSV`, `BILBAO_VAULT_VIDEOS`); las llaves las encontró en el `.env` de `proyecto20x` (no había `.env` en la copia).

- Con rutas inexistentes y sin llaves: `python correr_todo.py` listó los 4 problemas en español con su arreglo, sin traceback, y salió con código 2.
- `python correr_todo.py --solo-fase1` (fase 1 completa): salió 0, 450 videos, mismo mejor tema y `semillas.json` **idéntico** al de la corrida real.
- `python runner.py --etapa buscar --busquedas 1` con estado vacío: 1 búsqueda (100 unidades), 24 Shorts nuevos, corrida 1, estado creado desde cero. No se analizó ni se escribió nada.
- `python correr_todo.py --sin-fase1 --etapa informe` con estado vacío: escribió `andres.html` sin errores.
- La copia se borró al terminar.

## 7. Tests (solo los de esta carpeta)

`python -m pytest tests parte2\tests -q` → **61 pasan**: `tests\test_calculo.py` 17 (A ventas, B ángulos, C número y efecto), `tests\test_rutas.py` 6 (P1, P2, P4),
`parte2\tests\test_parte2.py` 38 (E términos prohibidos y bloqueo del guion que traduce, F es_traduccion y topes, G respaldo del juez, H coseno y
peso 30 %, tope de análisis por corrida, aviso de cuota con fecha, plan de búsquedas, tags, A3 CTA, voz caleña). El fixture del guion de CarEdge que
traduce confirma que el bloqueo por código y el tope del juez lo frenan, y que el guion transpuesto sí pasa.

## 8. Pendiente y límites

- `informe.html` y `andres.html` no se abrieron en un navegador ni se probaron en celular.
- Los términos prohibidos los propone Gemini; si se le escapa una palabra del mundo original el código no la ve (el juez con la transcripción es la segunda red).
  Algunas listas traen nombres propios o términos de poco uso; no hacen daño pero no bloquean nada.
- La selección previa al análisis usa el título y un juez de texto lite que es permisivo (pasan 249 de 339 virales).
- Los ángulos salen de un tema con 41 videos; son indicios. Las búsquedas por tags traen muchos Shorts en inglés (se prioriza el español a igual frecuencia).
- Los guiones son borradores: lo que dicen de la experiencia de Andrés está sin confirmar (`a confirmar por Andrés`). No predicen vistas.
- `shortcut`: el día de la cuota usa UTC-8 fijo; en horario de verano del Pacífico el aviso caduca 1 hora antes de lo real.
- No se hizo `git push` ni commit; la carpeta no está en git (`.gitignore` ya listo por si se versiona).
