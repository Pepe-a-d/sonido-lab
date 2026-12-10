# Efectos: referencia de recetas

Una receta es un JSON con `nombre` y una lista de `capas` que se suman. Cada capa es un oscilador con su envolvente y sus modificadores. Un archivo puede tener una receta, una lista o `{"efectos": [...]}`.

## Receta

| Clave | Qué hace | Por defecto |
| --- | --- | --- |
| `nombre` | Nombre del archivo (sin extensión) | nombre del JSON |
| `base` | Parte de un preset y cambia solo lo que escribas | — |
| `capas` | Lista de capas (ver abajo) | — |
| `ajustes_capas` | Lista de cambios por capa sobre la `base`: `[{"freq": 300}, {"volumen": 0.5}]` | — |
| `tono` | Multiplica todas las frecuencias (y los cortes de filtro). 0,8 = más grave, 1,25 = más agudo | 1 |
| `escala_tiempo` | Multiplica todos los tiempos. 0,7 = más corto y rápido, 1,5 = más largo | 1 |
| `eco` | `{"retardo": 0.12, "feedback": 0.35, "mezcla": 0.3, "corte": 3500}` | sin eco |
| `volumen` | Volumen relativo tras normalizar el pico a -1 dB (0,5 = la mitad). Sirve para equilibrar un juego de sonidos | 1 |
| `pico_db` | Pico final | -1 |
| `variaciones` | Número de versiones con el tono algo cambiado (`nombre_1`, `nombre_2`...) | 1 |
| `variacion_tono` | Cuánto varía el tono entre versiones (0,06 = ±6 %) | 0,06 |
| `semilla` | Fija el ruido aleatorio | según el nombre |

## Capa

| Clave | Qué hace |
| --- | --- |
| `onda` | `seno` (puro, suave), `triangulo` (suave, algo de cuerpo, típico de bajo de 8 bits), `cuadrada` (hueca, muy retro), `pulso` (con `ciclo` 0,125–0,35: más fina y nasal), `sierra` (brillante, agresiva) o `ruido` |
| `freq` | Frecuencia inicial en Hz. En `ruido` es la velocidad del ruido: alta (8000+) = siseo; baja (200–1000) = retumbo granulado. Sin `freq`, el ruido es blanco |
| `freq_fin`, `desliz`, `curva` | La frecuencia va de `freq` a `freq_fin` en `desliz` segundos (por defecto, toda la capa). `curva`: `exp` (natural, por defecto) o `lineal` |
| `saltos` | Cambios bruscos de nota: `[[0.075, 1319]]` = a los 0,075 s pasa a 1319 Hz |
| `arpegio` | `{"notas": [0, 4, 7, 12], "paso": 0.06, "bucle": false}`: semitonos sobre `freq`, una nota cada `paso` segundos |
| `vibrato` | `{"prof": 0.3, "vel": 6, "retardo": 0.2}`: `prof` en semitonos, `vel` en Hz |
| `tremolo` | `{"prof": 0.5, "vel": 12}`: el volumen sube y baja (zumbido, alarma, motor) |
| `env` | Envolvente: `a` ataque, `d` caída, `s` nivel sostenido (0–1), `h` cuánto se mantiene, `r` relajación (todo en segundos), `curva` (2 = natural, 3 o más = caída más rápida al principio) |
| `dur` | Duración total fija: el mantenido `h` se calcula solo |
| `filtro` | `{"tipo": "paso_bajo", "corte": 2000, "corte_fin": 400, "q": 0.7}`. Tipos: `paso_bajo` (quita agudos), `paso_alto` (quita graves) y `paso_banda`. `q` alto (2–8) = resonante, "uaa" |
| `distorsion` | 0–1: satura y ensucia (golpes, daño, motores) |
| `bits`, `decimar` | Textura lo-fi: `bits` 3–6 cuantiza, `decimar` 2–8 baja la frecuencia de muestreo |
| `volumen` | Volumen de la capa dentro de la mezcla |
| `inicio` | Retraso de la capa en segundos |
| `repetir` | `{"veces": 3, "cada": 0.1, "atenuar": 0.8}`: repite la capa (aplausos, doble pitido, rebotes) |
| `crudo` | `true` quita el antialias de la cuadrada y la sierra (más sucio, más NES) |

Los cambios de nota (`saltos`, `arpegio`) esperan al principio del ciclo de la onda, así que no meten clics.

## Recetas por tipo

| Sonido | Cómo se construye |
| --- | --- |
| Salto | `pulso` o `cuadrada` 250→650 Hz en ~0,15 s, `exp`; envolvente corta (0,2–0,3 s en total) |
| Moneda, gema | `cuadrada` aguda (900–1400 Hz) con un `saltos` hacia arriba (una cuarta o una quinta) a los ~0,07 s; caída de 0,2 s; eco corto |
| Golpe, puñetazo | `ruido` muy corto con `paso_bajo` que se cierra + `seno` 180→50 Hz con algo de `distorsion`; menos de 0,2 s |
| Explosión | `ruido` con `freq` 2500→90 y `paso_bajo` 5000→250, relajación larga (0,8–1,2 s) + `seno` 70→30 Hz; eco opcional |
| Disparo | `ruido` 6000→600 con `paso_bajo` que cae + `seno` 300→60 muy corto |
| Láser | `sierra` o `pulso` 1800→180 Hz en ~0,2 s |
| Clic de interfaz | `seno` 2000→1400 en 20–30 ms + un toque de `ruido` con `paso_alto`. Total < 50 ms |
| Hover, mover el menú | `cuadrada` o `seno` 700–900 Hz, 50–80 ms, `volumen` 0,5–0,7 |
| Aceptar | dos notas hacia arriba (`saltos`); cancelar o atrás: dos notas hacia abajo |
| Error | `sierra` o `cuadrada` grave (120–200 Hz), `repetir` 2 veces |
| Subida de nivel, logro | `arpegio` mayor `[0, 4, 7, 12, 16, 19, 24]` con `cuadrada` + `triangulo` una octava abajo, vibrato al final y eco |
| Power-up | subida larga (0,5 s) con `vibrato` rápido (vel 12–18) |
| Daño | caída de tono con `tremolo` rápido y algo de `decimar` o `distorsion` |
| Derrota, game over | `arpegio` hacia abajo, lento (paso 0,1–0,15) |
| Campanita, notificación | varios `seno` inarmónicos (×1, ×2,76, ×5,4) con caída larga y `curva` 3 |
| Paso | `ruido` con `paso_bajo` 600–1200 Hz, ~60 ms + `seno` grave; `variaciones` 3–4 |
| Motor, zumbido | `sierra` grave (60–120 Hz) con `tremolo` y `paso_bajo`; para cambios de régimen, `freq_fin` |
| Viento, ambiente | `ruido` con `paso_banda` y `q` 1–3, `corte`→`corte_fin` lento, ataque y relajación largos |

## Lo que dice la persona → qué tocar

| Comentario | Cambio |
| --- | --- |
| más grave / más agudo | `tono` 0,8 / 1,25 (o `freq` y `freq_fin` de la capa principal) |
| más corto / más largo | `escala_tiempo` 0,7 / 1,4, o `env.h` y `env.r` |
| más seco | quita `eco`, baja `env.r` |
| más espacio, más "épico" | `eco` con más `mezcla`, relajación más larga, capa grave añadida |
| chillón, molesta | `paso_bajo` (`corte` 3000–5000), cambia `sierra`/`cuadrada` por `triangulo` o `pulso` 0,5, baja `tono` |
| apagado, sin vida | sube el `corte` o quita el filtro, usa `cuadrada`/`sierra`, añade una capa aguda suave |
| más contundente, más pegada | ataque 0–1 ms, capa `seno` grave con `distorsion` 0,2–0,4 |
| suena más flojo que los demás | el pico ya está a −1 dB, así que hay que hacerlo más denso: sube `env.s` y `env.h` (más tiempo a tope), usa `distorsion` 0,5–0,8 o `cuadrada`/`sierra` en vez de `seno`. Compara por `rms_dbfs` |
| blando, sin ataque | baja `env.a` a ≤ 2 ms y añade un transitorio de `ruido` corto |
| más retro, más 8 bits | `cuadrada` o `pulso`, `crudo: true`, `bits` 4–6 |
| más moderno, más limpio | `seno`/`triangulo`, filtros suaves, sin `bits` |
| más alegre / más triste | intervalos que suben y mayores (4, 7, 12) / que bajan y menores (3, 8, −2) |
| suena igual cada vez | `variaciones` 3–4 |
| no se oye en el juego | `volumen` 1, menos graves (los altavoces pequeños no los dan), más medios (1–3 kHz) |
