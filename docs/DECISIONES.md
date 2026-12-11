# Decisiones

| Decisión | Por qué |
|---|---|
| La fase 1 usa solo código (pandas, numpy), sin Gemini ni APIs | Cada cifra del informe debe salir de un cálculo que otra persona pueda repetir y auditar. Además es gratis y corre sin red |
| Las notas del vault se leen con Python, sin MCP de Obsidian | Menos piezas y funciona igual en otro PC |
| Los videos que venden quedan fuera de los modelos a copiar | Un video que pide "comenta X" o vende un programa rinde por la oferta, no por su formato |
| Mejor tema = 0,5 mediana + 0,3 % en top 20 + 0,2 consistencia; margen con 2.000 remuestreos | Un solo número no dice si el #1 gana por poco. El margen lo muestra (hoy es chico) |
| La fase 2 reusa la máquina de referentes sin modificarla | Evita duplicar búsqueda, filtro viral y métricas. Se extiende por subclases en `pasos_andres.py` |
| La máquina va como submódulo fijado al commit `4984d2c` | Otro PC corre exactamente lo que se probó |
| Estado en JSON (`store_json.py`) y no en Supabase | No hace falta base de datos para una persona. Se reanuda copiando la carpeta |
| Guion que transpone, no traduce | Una traducción del Short original no usa la voz ni el mundo de Andrés. El juez recibe la transcripción y dice `es_traduccion` |
| Bloqueos y topes de nota en código | El modelo no puede saltárselos: palabras prohibidas, traducción (máx. 4), CTA que vende o duración fuera de 30 a 60 s (máx. 3) |
| Umbrales virales fijos: 500.000 vistas y 30.000 likes | Si no hay candidatos se informa; no se bajan para llenar la lista |
| Juez con `gemini-3.8-flash` y respaldo `gemini-3.5-flash-lite` | Aprovecha la cuota gratis; el informe dice qué modelo puso cada nota |
| Tope por corrida y freno propio de llamadas | La cuota gratis es limitada: 12 por minuto, 3 en paralelo, 90 por corrida. Si se agota el día, el runner para limpio |
| Una corrida no repite lo ya hecho | Ahorra cuota y deja que cada corrida traiga algo nuevo |
| `rutas.py` revisa requisitos y explica en español qué falta | Un evaluador que clona el repo ve el arreglo, no un traceback |
| Datos, salida y estado fuera del repo; muestra en `docs/ejemplos/` | Los datos son de 30X. El repo es privado y la muestra deja ver el resultado sin correr nada |
