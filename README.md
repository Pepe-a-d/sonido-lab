# sonido-lab

Skill para Claude Code que genera **efectos de sonido y música como archivos de audio** (WAV, MP3, OGG) con herramientas gratuitas: sin MCP, sin APIs de pago y sin `pip install`.

- **Efectos**: se sintetizan por código a partir de recetas JSON (osciladores, envolventes, deslizamiento de tono, arpegios, filtros, eco...), al estilo de sfxr o ZzFX. Trae 16 presets (salto, moneda, golpe, explosión, clic, subida de nivel, láser, daño, power-up...) que se retocan con `tono` y `escala_tiempo`.
- **Música**: Claude compone en una notación de texto (notas, acordes por nombre, rejillas de batería y comprobación de compases) que se convierte en MIDI. Luego se renderiza con **FluidSynth** y el SoundFont gratuito **GeneralUser GS**, o en **modo chip** de 8 bits, que no necesita nada. Admite bucles sin cortes para juegos y sale normalizada a -14 LUFS.
- **Revisión**: Claude no oye, así que cada sonido pasa por `revisar.py`. Mide la duración, el pico, la sonoridad, el contorno de tono (sube, baja o salta), el reparto de energía (graves, medios, agudos), los silencios y los cortes bruscos, y dibuja un espectrograma que Claude mira antes de entregar.
- **Modo realista**: cuando el encargo pide sonido que no suene sintetizado, los efectos se montan por capas con grabaciones CC0 (Kenney, Versilian) y, para lo que no está grabado, con **IA local** (Stable Audio 3, en tu propio equipo y sin cuenta). La música suena con una **orquesta de cámara grabada** (VSCO 2 Community Edition y VCSL, CC0) a partir de la misma partitura. Cada sonido guarda de dónde sale cada capa y su licencia.
- **Página para escuchar**: `demo.py` crea un HTML con cada sonido, sus medidas y su espectrograma, más un campo de comentario por sonido y un botón que copia los comentarios para pegárselos a Claude.

Solo necesita Python 3.8+ y ffmpeg. FluidSynth y el SoundFont son opcionales, y `preparar.py` los instala. El modo realista se instala con `preparar.py --realista`: un entorno de Python propio (numpy, scipy, soundfile; ~0,5 GB), los samples CC0 (~0,3 GB) y, si el equipo da, el modelo de IA que cabe (~2,5 GB en un Mac con Apple Silicon; tabla en `references/realista-ia.md`).

## Instalar

En Claude Code:

```
/plugin marketplace add Pepe-a-d/sonido-lab
/plugin install sonido-lab@sonido-lab
```

O a mano: copia `skills/sonido-lab` en `~/.claude/skills/`.

La primera vez, Claude ejecuta `scripts/preparar.py`, que instala ffmpeg y FluidSynth (con Homebrew en Mac, apt o dnf en Linux, y winget, choco o scoop en Windows) y descarga el SoundFont (~31 MB) a la caché del usuario.

## Usar

Pídeselo a Claude con tus palabras:

> Hazme los sonidos del juego: salto, moneda, golpe, explosión y un clic para el menú, en estilo 8 bits, en ogg y mp3.

> Compón una música de 60 s en bucle para el menú, tranquila, con flauta y marimba.

> Haz los sonidos de un juego de fantasía medieval: espada, escudo, hechizo, pasos en piedra, puerta y un rugido, y las músicas de exploración y combate. Que suenen reales, no sintetizados.

Claude escribe las recetas o la partitura, las genera, las revisa con los espectrogramas y te da una página para escucharlas. Escribe en cada sonido lo que cambiarías ("más grave", "más corto", "menos chillón"), pulsa **Copiar comentarios para Claude** y pégaselo.

También se pueden usar los scripts directamente:

```bash
S=skills/sonido-lab/scripts
python3 $S/efectos.py --lista
python3 $S/efectos.py --preset salto moneda -o sonidos/efectos --formatos wav,mp3
python3 $S/musica.py skills/sonido-lab/ejemplos/cancion-demo.json -o sonidos/musica
python3 $S/revisar.py sonidos/efectos
python3 $S/demo.py sonidos/efectos sonidos/musica -o sonidos/index.html
```

## Demo

[`demo/`](demo) tiene 12 efectos y una pieza de 30 s en dos versiones (FluidSynth y chip), con sus espectrogramas y la página `demo/index.html`. Se vuelve a generar con:

```bash
python3 skills/sonido-lab/ejemplos/crear_demo.py demo
```

[`demo-fantasia/`](demo-fantasia) es la del modo realista: 10 efectos de un juego de fantasía medieval (espada, choque de escudo, hechizo, pasos en piedra, puerta de madera, monedas, poción, flecha, impacto y rugido) y dos músicas orquestales de 60 s en bucle (exploración y combate). Abre `demo-fantasia/index.html`; cada sonido dice de qué grabaciones o de qué descripción de IA sale. Recetas y partituras en `skills/sonido-lab/ejemplos/fantasia/`.

## Estructura

```
skills/sonido-lab/
  SKILL.md               el método que sigue Claude
  references/            efectos.md, musica.md, revision.md, realista.md, realista-ia.md
  scripts/               preparar, efectos, musica, midi, revisar, demo, comun + presets_efectos.json
  scripts/realista/      catalogo.json, descargar (samples), orquesta (sampler), disenar (efectos por capas), ia
  ejemplos/              cancion-demo.json, crear_demo.py y fantasia/ (efectos.json, exploracion.json, combate.json)
```

## Límites

No hace voces ni diálogo. La orquesta es de cámara (unos 20 instrumentos, sin coro ni legato real), así que no llega a una banda sonora de estudio grande. La IA local es pequeña: va bien para magia, criaturas, líquidos y ambientes, y mal para sonidos metálicos concretos, que se hacen con grabaciones.

Probado en macOS (Python 3.15, ffmpeg 8, FluidSynth 2.6; modo realista en un Mac M2 de 8 GB con MLX). Las rutas de instalación de Windows y Linux están escritas pero sin probar.

## Créditos

- [GeneralUser GS](https://github.com/mrbumpy409/GeneralUser-GS), de S. Christian Collins: SoundFont gratuito. Se descarga, no se incluye en el repo.
- [FluidSynth](https://www.fluidsynth.org) y [FFmpeg](https://ffmpeg.org).
- [VSCO 2 Community Edition](https://github.com/sgossner/VSCO-2-CE) y [Versilian Community Sample Library](https://github.com/sgossner/VCSL), de Versilian Studios: CC0. Se descargan, no se incluyen.
- [Kenney](https://kenney.nl) (RPG Audio e Impact Sounds): CC0. Se descargan, no se incluyen.
- [Stable Audio 3](https://github.com/Stability-AI/stable-audio-3) (Stability AI): runtimes MIT, pesos con la Stability AI Community License. Se descargan, no se incluyen. Los efectos de la demo que llevan capas de IA están sujetos a esa licencia (gratis por debajo de 1 M$ de ingresos al año).

Licencia MIT.
