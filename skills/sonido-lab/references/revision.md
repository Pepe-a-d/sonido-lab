# Revisar sin oír

`revisar.py` es tu forma de escuchar. Da números (en pantalla y en `revision/informe.json`) y dibujos (`revision/<nombre>.png` y `revision/hoja.png`). Usa las dos cosas: los números para comprobar, la imagen para entender.

## La imagen

Cada PNG tiene dos partes:

- **Arriba, el espectrograma**: el tiempo va en horizontal (escala arriba y abajo), la frecuencia en vertical (Hz a la izquierda) y el color es la intensidad (negro = nada, morado = flojo, rojo, amarillo y blanco = fuerte). En los efectos la frecuencia va en escala logarítmica, de 20 Hz a 16 kHz. En la música es lineal hasta 8 kHz.
- **Abajo, la forma de onda**: el volumen a lo largo del tiempo (envolvente, cortes y silencios).

Qué buscar:

| Lo que ves | Qué significa |
| --- | --- |
| Líneas horizontales paralelas | Sonido con tono (la más baja es la nota; las demás, sus armónicos). Muchos armónicos = timbre brillante (cuadrada, sierra); uno solo = seno |
| Líneas que suben o bajan | Deslizamiento de tono. Comprueba que va en la dirección que querías |
| Escalones | Arpegio o saltos de nota. Cuenta los escalones y compáralos con tus notas |
| Mancha difusa sin líneas | Ruido (explosión, disparo, viento) |
| Mancha que se oscurece por arriba con el tiempo | Paso bajo que se cierra: suena cada vez más apagado |
| Línea vertical de arriba abajo | Transitorio: un ataque, un cambio de nota o un golpe. Es normal al empezar y en los cambios de nota que pediste. Si aparece donde no hay ningún evento, es un clic |
| Líneas verticales a intervalos regulares que se apagan | Repeticiones del eco |
| Franja amarilla y blanca abajo del todo | Mucha energía grave (bien en golpes y explosiones; mal en un clic de interfaz) |
| Forma de onda plana arriba y abajo, "cuadrada" | Saturación |
| Forma de onda que termina de golpe | Corte brusco: clic al final |

En música, tienen que verse las secciones: dónde entra cada pista, los platillos (líneas verticales al principio de cada sección), las notas de la melodía como trazos horizontales cortos y ningún hueco negro que no hayas escrito.

## Los números

| Medida | Bueno para efectos | Bueno para música |
| --- | --- | --- |
| `duracion_s` | lo que pediste (interfaz < 0,15 s; juego 0,1–1,5 s) | lo compuesto, más la cola (sin `bucle`) |
| `pico_dbfs` | entre −3 y −1 | entre −2 y −0,5 |
| `pico_real_dbtp` | ≤ −1 (si no, saturará en MP3) | ≤ −1 |
| `lufs` | solo se mide si dura más de ~0,4 s | −14 ± 1 (o el `lufs` que pusiste) |
| `rms_dbfs` | −20 a −8 (más alto = suena más fuerte). Es la medida que sirve para comparar unos efectos con otros | — |
| `empalme_salto` | — | solo en bucles: diferencia entre la última y la primera muestra (0 = empalme perfecto; más de 0,25 = clic) |
| `silencio_inicio_s` | 0 (si no, suena con retraso) | da igual |
| `ataque_ms` | golpes, clics y monedas: 0–10; pads y subidas: más | — |
| `energia_%` | ver tabla de abajo | el bajo y el bombo dan los graves; si los graves pasan del 60 %, suena embarrado |
| `brillo_hz` | más alto = más agudo y brillante. Úsalo para comparar dos versiones ("más grave" debe bajarlo) | 400–1500 es lo normal |
| `tono` | `tendencia` (sube, baja o estable), notas de inicio y final, número de `saltos` | no se mide |
| `ruidoso_%` | porcentaje del sonido que es ruido; si es alto, el tono es `poco_fiable` | — |
| `lra_lu` | — | rango dinámico: 1–4 es constante (bucle de juego), 5–10 tiene partes suaves y fuertes |
| `avisos` | todos se corrigen o se justifican | ídem |

**Energía esperada por tipo de sonido**

| Sonido | Graves (<250) | Medios (250–2k) | Medios-agudos (2–6k) | Agudos (>6k) |
| --- | --- | --- | --- | --- |
| Golpe, explosión, bombo | 50–90 % | 10–40 % | poco | poco |
| Salto, láser, menú | ~0 % | 70–95 % | 5–25 % | poco |
| Moneda, campanita, clic | 0 % | 50–95 % | 5–40 % | algo |
| Charles, siseo, viento | 0 % | poco | mucho | mucho |

Un clic de interfaz con graves, o una explosión sin ellos, está mal aunque suene "bien" en los números de volumen.

## Un ciclo de corrección

1. Escribe en una línea qué debería ser cada sonido ("salto: sube de ~250 a ~600 Hz, 0,2 s, sin graves").
2. Compara con el informe y la imagen. Anota las diferencias.
3. Cambia un parámetro cada vez, el que explique la diferencia (tabla de `efectos.md`), y vuelve a generar y revisar solo ese sonido.
4. Al terminar, vuelve a generar la página con `demo.py` para que la persona escuche la versión final.
