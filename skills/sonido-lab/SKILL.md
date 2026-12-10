---
name: sonido-lab
description: Genera efectos de sonido y música como archivos de audio (WAV, MP3, OGG) con herramientas gratuitas y sin MCP ni servicios de pago. Los efectos se sintetizan por código a partir de recetas JSON (estilo sfxr/ZzFX); la música se compone como partitura (notación propia → MIDI) y se renderiza con FluidSynth y el SoundFont GeneralUser GS, o en modo chip de 8 bits sin instalar nada. Con el modo realista los efectos se montan por capas con grabaciones CC0 (Kenney, Versilian) e IA local (Stable Audio 3, sin cuenta) y la música suena con orquesta grabada (VSCO 2 CE, VCSL). Como Claude no oye, cada sonido pasa por una revisión con ffmpeg (duración, pico, sonoridad, contorno de tono, reparto de energía y espectrograma que Claude mira) y se entrega con una página HTML para escucharlo y comentarlo. Úsalo siempre que el usuario quiera sonidos, efectos de sonido, SFX, música, banda sonora, jingle, melodía, bucle de música, sonidos para un juego, una app o un vídeo, sonido realista o que no suene sintetizado, música orquestal o épica, un archivo MIDI o un "pitido", aunque no nombre este skill. También para retocar sonidos ya hechos con él ("más grave", "más corto", "menos chillón").
---

# sonido-lab

Haces sonido sin oírlo. Por eso el método es siempre el mismo: **escribir → generar → medir y mirar → corregir → entregar con una página para que la persona escuche y opine**. Nunca entregues un sonido que no hayas revisado con `revisar.py` y cuyo espectrograma no hayas mirado.

Todo vive en `scripts/` (Python estándar, sin pip; el modo realista instala su propio entorno con numpy y scipy en la caché). Rutas relativas a la carpeta de este skill; llámalo como `python3 <skill>/scripts/...`.

| Script | Qué hace |
| --- | --- |
| `preparar.py` | Comprueba e instala sin preguntar ffmpeg, FluidSynth y el SoundFont (~31 MB, en la caché del usuario). |
| `efectos.py` | Recetas JSON → WAV/MP3/OGG. `--lista` muestra los presets. |
| `musica.py` | Canción JSON → `.mid` → WAV (FluidSynth o `--modo chip`) → MP3/OGG, normalizada a -14 LUFS. |
| `revisar.py` | Mide cada audio y dibuja su espectrograma y forma de onda. Son tus oídos. |
| `demo.py` | Página HTML con reproductores, medidas, espectrogramas, procedencia y comentarios para copiar. |
| `realista/descargar.py` | Baja los samples CC0 (orquesta, percusión y foley) a la caché, en FLAC. |
| `realista/orquesta.py` | Sampler orquestal: lo usa `musica.py --modo orquesta`. |
| `realista/disenar.py` | Efectos realistas por capas: grabaciones + IA, recortadas, afinadas, filtradas y mezcladas. |
| `realista/ia.py` | IA local (Stable Audio 3): detecta el equipo, instala el modelo que cabe y genera. |

## 0. Preparar (una vez por máquina)

```bash
python3 <skill>/scripts/preparar.py
```

Al final imprime un JSON. Si `musica` dice `chip (8 bits)` es que FluidSynth no se pudo instalar: la música sale igual, pero con ondas de 8 bits. Díselo a la persona si pidió sonido realista.

Para sonido realista, `python3 <skill>/scripts/preparar.py --realista` hace además dos cosas. Detecta el equipo (sistema, RAM, núcleos, GPU, disco) e instala el modelo de IA local que cabe: Stable Audio 3, sin cuenta ni token. También baja los samples CC0. El JSON dice en `realista` el nivel elegido (`ninguno`, `pequeño` o `medio`) y por qué. La tabla de niveles, umbrales y tamaños está en `references/realista-ia.md`. Para generar: `scripts/realista/ia.py "<descripción en inglés>" --pulir`. Con efectos de impacto pide 6-10 s y añade `--primer-golpe`, porque sm-sfx con 1-3 s suele dar un retumbe grave sin agudos. Revisa siempre con `revisar.py`.

## 1. Entender el encargo

Antes de escribir nada, deja claro (preguntando solo lo que no puedas deducir del proyecto):

- **Lista de sonidos** con un nombre corto en minúsculas (`salto`, `moneda`, `musica_menu`) y para qué momento sirve cada uno.
- **Estilo**: retro de 8 bits, arcade, interfaz limpia, orquestal, lo-fi... Un juego pixel art pide chip; una app sobria pide clics suaves y cortos.
- **Destino y formato**: juego web → `ogg,mp3`; Unity o Godot → `wav` (u `ogg`); vídeo → `wav`. Por defecto `wav,mp3`. Para la **música en bucle** usa `ogg` (o `wav`): el MP3 añade un hueco al principio y muchos navegadores lo oyen al repetir.
- **Duración** aproximada: los efectos de interfaz duran menos de 0,15 s; los de juego, 0,1–1,5 s. La música de juego suele ser un bucle de 30–90 s.
- **Dónde guardarlos**: por defecto `sonidos/efectos` y `sonidos/musica` dentro del proyecto.

**Elige el camino según lo que pidan** (si no lo dicen, deduce del proyecto):

| Piden | Efectos | Música |
| --- | --- | --- |
| retro, 8 bits, pixel art, arcade | `efectos.py` (síntesis) | `musica.py --modo chip` |
| interfaz limpia, ciencia ficción, estilizado | `efectos.py` | `musica.py` (FluidSynth) |
| realista, "que no suene sintetizado", fantasía, épico, orquestal, cine, foley | `realista/disenar.py` (grabaciones + IA) | `musica.py --modo orquesta` |

Sé sincero con los límites: no hace voces ni diálogo, ni música con calidad de estudio grande (la orquesta es de cámara, unos 20 instrumentos, sin coro ni legato real). La IA local es pequeña: va bien para texturas (magia, rugidos, burbujas, ambientes) y mal para sonidos concretos con brillo metálico (una espada, una moneda): para esos usa grabaciones. Si piden algo que no se puede, dilo antes de empezar.

## 2. Efectos de sonido

1. Mira los presets con `efectos.py --lista`. Para la mayoría de los encargos, parte de uno y cámbialo.
2. Escribe un JSON con la lista de efectos. Lee `references/efectos.md` para ver todos los parámetros, las recetas por tipo de sonido y la tabla "lo que dice la persona → qué parámetro tocar". Ejemplo:

```json
{"efectos": [
  {"nombre": "salto", "base": "salto", "tono": 1.15},
  {"nombre": "gema", "base": "moneda", "tono": 1.3, "escala_tiempo": 0.8},
  {"nombre": "puerta", "capas": [
    {"onda": "ruido", "freq": 1800, "freq_fin": 300, "env": {"a": 0.01, "d": 0.3, "s": 0, "r": 0.1},
     "filtro": {"tipo": "paso_bajo", "corte": 1200}}]}
]}
```

3. Genera: `python3 <skill>/scripts/efectos.py efectos.json -o sonidos/efectos --formatos wav,mp3`
   - Deja la receta final de cada efecto en `sonidos/efectos/recetas/<nombre>.json`. Para retocar uno, edita ese archivo y vuelve a generar solo ese: `efectos.py sonidos/efectos/recetas/<nombre>.json -o sonidos/efectos`.
   - Para los sonidos que se repiten mucho (pasos, golpes, disparos), usa `"variaciones": 3` y saldrán `paso_1..3` con el tono un poco distinto, para que no cansen.

## 3. Música

1. **Planifica antes de escribir notas**. Si el encargo dice retro, 8 bits, chiptune o pixel art, usa `--modo chip`; si no, FluidSynth. Decide también tonalidad, tempo, compás, forma (p. ej. `intro A B A final`, o `A B` en bucle), instrumentos y el papel de cada uno (melodía, acompañamiento, bajo, batería). `references/musica.md` trae progresiones y tempos por estilo, la tabla de instrumentos y la notación completa.
2. Escribe la canción en JSON (mira `ejemplos/cancion-demo.json`). Reglas que evitan casi todos los fallos:
   - Separa los compases con `|`: el script avisa si uno no dura lo que debe.
   - Todas las pistas de una sección deben durar lo mismo. Si una dura justo la mitad o un cuarto (como un patrón de batería de un compás), se repite sola hasta llenar la sección.
   - La melodía va entre C4 y C6, el bajo entre E1 y C3, y los acordes del pad hacia la octava 3–4. Si se pisan, se emborrona.
   - Para música de juego que se repite, pon `"bucle": true`: la cola de la reverb se pasa al principio y el archivo dura exactamente lo que dura la música, así que empalma sin cortes.
3. Genera: `python3 <skill>/scripts/musica.py cancion.json -o sonidos/musica --formatos wav,mp3`
   - Lee los avisos `⚠`. Un compás mal medido o una pista más corta que la sección es un error tuyo: corrígelo antes de seguir.
   - `--modo chip` da la versión de 8 bits. `--solo-midi` deja solo el `.mid` (se puede abrir en GarageBand, Logic o cualquier editor MIDI para cambiar instrumentos).

## 3b. Modo realista

Prepara una vez con `python3 <skill>/scripts/preparar.py --realista` (ver el apartado 0). Lo pesado corre con el Python del entorno realista, `<caché>/venv/bin/python` (en Windows `Scripts\python.exe`); en los ejemplos, `$PY`. Todo está en `references/realista.md`: instrumentos, formato de las recetas, qué fuente usar para cada tipo de efecto y cómo describir a la IA.

**Música con orquesta grabada.** La misma notación de siempre; cada pista elige instrumento con `"realista": "violines:spic"` (instrumento:técnica, p. ej. `chelos`, `trompas:stac`, `arpa_celta`, `timbales`) y la canción lleva `"realista": true`. `python3 <skill>/scripts/musica.py cancion.json --modo orquesta`. Escribe para la orquesta: cuerdas sostenidas con `articulacion: 1`, ostinatos en `spic`, la melodía en una madera o un metal y el acompañamiento 6-8 dB por debajo. Ejemplos completos: `ejemplos/fantasia/exploracion.json` y `combate.json`.

**Efectos por capas.** Busca fuentes con `$PY <skill>/scripts/realista/disenar.py --buscar "door|creak"`. Si ninguna grabación encaja, genera candidatos de IA con `realista/ia.py "<descripción en inglés>" --semillas 1-4` y elige con `revisar.py`. Escribe una receta (lista de capas con fuente, inicio, tono, dB, filtro y fundido) y genera: `$PY <skill>/scripts/realista/disenar.py efectos.json -o sonidos/efectos --formatos wav,mp3,ogg`. Ejemplo con los 10 efectos de un juego de fantasía: `ejemplos/fantasia/efectos.json`. Cada efecto deja `<nombre>.fuentes.json` con la procedencia y la licencia de cada capa, y la página de `demo.py` la enseña.

## 4. Revisar (obligatorio)

```bash
python3 <skill>/scripts/revisar.py sonidos/efectos --tipo efecto
python3 <skill>/scripts/revisar.py sonidos/musica --tipo musica
```

Después **mira con la herramienta de leer archivos** `revision/hoja.png` (todos los espectrogramas juntos, sin nombres, en el orden que imprime el script) y la imagen suelta de cada sonido que te haga dudar. Compara cada sonido con lo que querías que fuera. `references/revision.md` explica cómo leer las imágenes y las medidas. En resumen:

- **Tono**: un salto debe *subir*, una caída o un daño deben *bajar*, una moneda debe dar *un salto hacia arriba*. Si el contorno no coincide, el sonido está mal aunque las otras medidas sean buenas.
- **Energía**: un golpe o una explosión necesitan graves; un clic o una moneda viven en los medios y agudos.
- **Avisos**: saturación, silencio al principio (en un efecto suena con retraso), corte brusco (clic), sonoridad de la música lejos de -14 LUFS. En los bucles no se avisa del corte final: se mide el empalme (`empalme_salto`, 0 = perfecto).
- **Equilibrio entre efectos**: compáralos por `rms_dbfs` (sale en todos). Si uno queda mucho más flojo que el resto, sube su nivel sostenido o su duración, como explica `references/efectos.md`.
- **En música**: en el espectrograma se tienen que ver las secciones que compusiste (dónde entra cada pista, dónde suena el platillo) y ningún hueco de silencio que no pediste.

Corrige y vuelve a generar hasta que todo cuadre. Como mucho, haz tres vueltas por sonido. Si después sigue sin convencerte, entrégalo y di qué dudas tienes.

## 5. Entregar

```bash
python3 <skill>/scripts/demo.py sonidos/efectos sonidos/musica -o sonidos/index.html --titulo "Sonidos de <proyecto>"
```

Abre la página (o di cómo abrirla: basta con doble clic). Pide a la persona que escuche y escriba en el campo de cada sonido lo que cambiaría. El botón **Copiar comentarios para Claude** le deja el texto listo para pegártelo. Con esos comentarios, usa la tabla de `references/efectos.md` (o el apartado de retoques de `references/musica.md`) para traducir "más grave", "más corto", "menos chillón", "más épico"... a parámetros, vuelve a generar, revisa y actualiza la página.

En el mensaje final da la lista de archivos con su ruta y duración, en modo realista de dónde sale cada sonido (grabación, IA o ambas, con su licencia), di qué no has podido comprobar (por ejemplo, cómo suena dentro del juego) y, si el proyecto es un juego web, cómo cargarlos (un `new Audio('sonidos/efectos/salto.mp3')` o el sistema de audio que ya use el proyecto).

## Errores frecuentes

- Escribir una canción entera sin barras `|`: los errores de medida no se ven hasta que suena mal.
- Normalizar a mano subiendo el `volumen`: los efectos ya salen con el pico a -1 dB. Usa `volumen` solo para equilibrar unos efectos con otros (0,5 = la mitad).
- Fiarse del "tono" medido en sonidos de ruido (explosiones, disparos): el informe lo marca como `[poco fiable]`. Fíjate en el brillo y en la energía.
- Entregar sin mirar la hoja de espectrogramas.
