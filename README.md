# sonido-claude

Skill para Claude Code que genera **efectos de sonido y música como archivos de audio** (WAV, MP3, OGG) con herramientas gratuitas: sin MCP, sin APIs de pago y sin `pip install`.

- **Efectos**: se sintetizan por código a partir de recetas JSON (osciladores, envolventes, deslizamiento de tono, arpegios, filtros, eco...), al estilo de sfxr o ZzFX. Trae 16 presets (salto, moneda, golpe, explosión, clic, subida de nivel, láser, daño, power-up...) que se retocan con `tono` y `escala_tiempo`.
- **Música**: Claude compone en una notación de texto (notas, acordes por nombre, rejillas de batería y comprobación de compases) que se convierte en MIDI. Luego se renderiza con **FluidSynth** y el SoundFont gratuito **GeneralUser GS**, o en **modo chip** de 8 bits, que no necesita nada. Admite bucles sin cortes para juegos y sale normalizada a -14 LUFS.
- **Revisión**: Claude no oye, así que cada sonido pasa por `revisar.py`. Mide la duración, el pico, la sonoridad, el contorno de tono (sube, baja o salta), el reparto de energía (graves, medios, agudos), los silencios y los cortes bruscos, y dibuja un espectrograma que Claude mira antes de entregar.
- **Página para escuchar**: `demo.py` crea un HTML con cada sonido, sus medidas y su espectrograma, más un campo de comentario por sonido y un botón que copia los comentarios para pegárselos a Claude.

Solo necesita Python 3.8+ y ffmpeg. FluidSynth y el SoundFont son opcionales, y `preparar.py` los instala.

## Instalar

En Claude Code:

```
/plugin marketplace add Pepe-a-d/sonido-claude
/plugin install sonido-claude@sonido-claude
```

O a mano: copia `skills/sonido-claude` en `~/.claude/skills/`.

La primera vez, Claude ejecuta `scripts/preparar.py`, que instala ffmpeg y FluidSynth (con Homebrew en Mac, apt o dnf en Linux, y winget, choco o scoop en Windows) y descarga el SoundFont (~31 MB) a la caché del usuario.

## Usar

Pídeselo a Claude con tus palabras:

> Hazme los sonidos del juego: salto, moneda, golpe, explosión y un clic para el menú, en estilo 8 bits, en ogg y mp3.

> Compón una música de 60 s en bucle para el menú, tranquila, con flauta y marimba.

Claude escribe las recetas o la partitura, las genera, las revisa con los espectrogramas y te da una página para escucharlas. Escribe en cada sonido lo que cambiarías ("más grave", "más corto", "menos chillón"), pulsa **Copiar comentarios para Claude** y pégaselo.

También se pueden usar los scripts directamente:

```bash
S=skills/sonido-claude/scripts
python3 $S/efectos.py --lista
python3 $S/efectos.py --preset salto moneda -o sonidos/efectos --formatos wav,mp3
python3 $S/musica.py skills/sonido-claude/ejemplos/cancion-demo.json -o sonidos/musica
python3 $S/revisar.py sonidos/efectos
python3 $S/demo.py sonidos/efectos sonidos/musica -o sonidos/index.html
```

## Demo

[`demo/`](demo) tiene 12 efectos y una pieza de 30 s en dos versiones (FluidSynth y chip), con sus espectrogramas y la página `demo/index.html`. Se vuelve a generar con:

```bash
python3 skills/sonido-claude/ejemplos/crear_demo.py demo
```

## Estructura

```
skills/sonido-claude/
  SKILL.md               el método que sigue Claude
  references/            efectos.md, musica.md, revision.md
  scripts/               preparar, efectos, musica, midi, revisar, demo, comun + presets_efectos.json
  ejemplos/              cancion-demo.json y crear_demo.py
```

## Límites

Hace muy bien sonidos sintéticos (retro, interfaz, ciencia ficción, impactos) y música instrumental con instrumentos General MIDI. No hace voces, ni grabaciones realistas (lluvia de verdad, un motor concreto), ni música con calidad de estudio.

Probado en macOS (Python 3.15, ffmpeg 8, FluidSynth 2.6). Las rutas de instalación de Windows y Linux están escritas pero sin probar.

## Créditos

- [GeneralUser GS](https://github.com/mrbumpy409/GeneralUser-GS), de S. Christian Collins: SoundFont gratuito. Se descarga, no se incluye en el repo.
- [FluidSynth](https://www.fluidsynth.org) y [FFmpeg](https://ffmpeg.org).

Licencia MIT.
