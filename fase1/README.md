# Fase 1: selector de mejores videos y mejor tema (sin IA, sin APIs)

`selector.py` lee `posts.csv` y las notas del vault de Obsidian (solo lectura), puntúa los videos de @andresbilbao, marca los que venden, elige el mejor tema y calcula sus ángulos. Escribe en `salida/`.

Archivos: `selector.py` (orquesta y escribe), `calculo.py` (todas las cuentas), `vault.py` (lee las notas .md), `informe.py` (informe.html). Pesos y reglas en `../config.yaml`.

Correr solo esta fase: `python correr_todo.py --solo-fase1`.

## Cómo puntúa

Siete señales, cada una pasada a percentil 0-100 dentro del set limpio; el puntaje es la suma ponderada
(pesos en `config.yaml`; si falta una señal se re-normaliza con las demás).

| Señal | Peso | Cálculo |
|---|---|---|
| alcance_ajustado | 25 % | vistas ÷ mediana de vistas de la cuenta en ±30 días |
| compartidos | 20 % | shares ÷ reach |
| guardados | 15 % | saved ÷ reach |
| retencion | 15 % | tiempo medio visto ÷ duración, entre 0 y 1 |
| gancho | 10 % | 100 − skip_rate |
| likes | 10 % | likes ÷ reach |
| comentarios | 5 % | comments ÷ reach; ×0,5 si el caption (o el CTA del vault) pide comentar |

Limpieza: videos de menos de 14 días van aparte; los reposts (primeros 80 caracteres de transcripción con ≥ 90 % de similitud) se reducen a la
versión con más vistas; mínimo de vistas (percentil 25). Mejor tema: `0,5 × puntaje mediano + 0,3 × % en top 20 + 0,2 × (100 − rango intercuartil)`,
con al menos 10 videos y sin «otro»; el margen entre #1 y #2 se mide con 2.000 remuestreos.

**Videos que venden** (`vende`): menciona un programa, CTA de comentar una palabra / DM / link, objetivo de vender, enfoque promocional, formato
anuncio, o frases como «Comenta X y…», «Aplica a…». No entran a `mejores_videos`. **Ángulos**: términos y pares de palabras de título, caption e
insights con mayor z de log-odds en la mitad de arriba del tema frente al resto del catálogo que no vende.

Tests: `python -m pytest fase1/tests -q`.
