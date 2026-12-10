# Música: notación, instrumentos y composición

## Canción

```json
{
  "nombre": "tema-menu", "titulo": "Menú principal",
  "tempo": 110, "compas": [4, 4],
  "forma": ["intro", "A", "B", "A"],
  "bucle": true, "lufs": -14, "swing": 0, "humanizar": 0.3,
  "pistas": [
    {"nombre": "melodia", "instrumento": "flauta", "volumen": 95, "pan": 0.1, "reverb": 50,
     "partes": {"A": "E5:4 G5:8 A5:8 ... | ...", "B": "..."}},
    {"nombre": "bateria", "bateria": true, "partes": {"A": {"pasos": 16, "bombo": "x...x...x...x..."}}}
  ]
}
```

| Clave | Qué hace |
| --- | --- |
| `tempo`, `compas` | Negras por minuto; `[4, 4]`, `[3, 4]`, `[6, 8]`... |
| `forma` | Orden de las secciones. Cada pista define en `partes` las secciones en las que suena; si no tiene una, calla en ella |
| `bucle` | `true` para música de juego que se repite: dura exactamente lo que la música y la cola de reverb se suma al principio, así que empalma sin cortes. Sin `bucle` se deja la cola y se funde |
| `lufs` | Sonoridad final (-14 es la de las plataformas; para música de fondo de un juego, -18 a -20) |
| `swing` | 0–0,5: retrasa las corcheas a contratiempo (0,33 ≈ swing de tresillo). `swing_nota: 16` para semicorcheas (lo-fi, hip-hop) |
| `humanizar` | 0–1: pequeñas variaciones de tiempo y fuerza para que no suene a máquina |
| `ganancia_fluidsynth` | Volumen interno de FluidSynth (0,6 por defecto; bájalo si el informe dice que satura antes de normalizar) |

Pista: `instrumento` (nombre o número General MIDI), `volumen` 0–127, `pan` −1 (izquierda) a 1 (derecha), `reverb` y `chorus` 0–127, `fuerza` (velocidad de las notas, 90 por defecto), `articulacion` (fracción de la nota que suena: 0,5 staccato, 0,92 normal, 1 legato), `octava_acordes` (octava de los `{acordes}`, 4 por defecto), `bateria: true` (canal 10) y `chip` (para cambiar la onda en el modo chip, p. ej. `{"onda": "pulso", "ciclo": 0.25}`).

## Notación de las partes

| Escritura | Significado |
| --- | --- |
| `C4:4` | Nota y duración. C4 = do central. Notas `C D E F G A B`, alteraciones `#` y `b` (`F#3`, `Bb4`) |
| `:1 :2 :4 :8 :16 :32` | redonda, blanca, negra, corchea, semicorchea, fusa |
| `:4.` `:8t` | con puntillo (×1,5) / tresillo (×2/3) |
| `E4` sin `:` | repite la última duración escrita |
| `r:4` | silencio |
| `C4+E4+G4:2` | varias notas a la vez |
| `{Am}:1` `{F#m7}3:2` | acorde por nombre (la cifra tras `}` es la octava). Tipos: mayor, `m`, `dim`, `aug`, `sus2`, `sus4`, `5`, `6`, `m6`, `7`, `maj7`, `m7`, `m7b5`, `dim7`, `9`, `maj9`, `m9`, `add9`, `madd9`, `7sus4` |
| `G4:2~ G4:8` | ligadura (suma las dos notas) |
| `C5:8@115` | fuerza de esa nota (1–127) |
| `!p !mp !mf !f !ff` | cambia la fuerza desde ahí |
| `\|` | barra de compás: se comprueba que cada compás dure lo que debe |
| `(A4:8 C5:8)x4` | repite el grupo |

**Batería**: o con nombres (`bombo:4 caja:4`, `bombo+charles:8`) o con una rejilla, que es lo más cómodo:

```json
{"pasos": 16, "bombo": "x...x...x...x...", "caja": "....x.......x...", "charles": "x.x.x.x.x.x.x.x."}
```

`x` golpe, `X` acento, `o` suave, `.` nada. `pasos` = pasos por compás. Cada fila puede durar varios compases, y una fila corta se repite si cabe un número exacto de veces. Para un platillo solo al empezar una sección de 4 compases: `"platillo": "X...............(................)x3"`.

Piezas: `bombo`, `caja`, `aro`, `palmas`, `charles`, `charles_pedal`, `charles_abierto`, `tom_suelo`, `tom_grave`, `tom_medio`, `tom_agudo`, `platillo`, `platillo2`, `ride`, `campana_ride`, `china`, `splash`, `pandereta`, `cencerro`, `shaker`, `triangulo`, `bongo_agudo`, `bongo_grave`, `conga`, `conga_agudo`, `conga_grave`, `timbal_agudo`, `timbal_grave`, `claves`, `bloque`, `guiro` (también en inglés: `kick`, `snare`, `hat`, `clap`, `crash`...).

Una parte más corta que su sección se repite sola si cabe un número exacto de veces (un compás de bajo en una sección de cuatro). Si no cabe, avisa.

## Instrumentos (General MIDI, GeneralUser GS)

| Familia | Nombres |
| --- | --- |
| Teclados | `piano`, `piano_brillante`, `piano_electrico`, `piano_electrico2`, `clavecin`, `organo`, `organo_rock`, `organo_iglesia`, `acordeon`, `armonica` |
| Percusión afinada | `celesta`, `glockenspiel`, `caja_musica`, `vibrafono`, `marimba`, `xilofono`, `campanas`, `kalimba`, `steel_drum` |
| Guitarras | `guitarra_nylon`, `guitarra_acero`, `guitarra_jazz`, `guitarra_limpia`, `guitarra_muteada`, `guitarra_saturada`, `guitarra_distorsion` |
| Bajos | `contrabajo`, `bajo` (eléctrico con dedos), `bajo_puado`, `bajo_sin_trastes`, `bajo_slap`, `bajo_sinte`, `bajo_sinte2` |
| Cuerdas | `violin`, `viola`, `chelo`, `contrabajo_arco`, `cuerdas`, `cuerdas_lentas`, `cuerdas_tremolo`, `pizzicato`, `arpa`, `cuerdas_sinte` |
| Voces | `coro`, `voz_oh`, `voz_sinte` |
| Metales | `trompeta`, `trompeta_sordina`, `trombon`, `tuba`, `trompa`, `metales`, `metales_sinte` |
| Madera | `flauta`, `flautin`, `flauta_dulce`, `flauta_pan`, `ocarina`, `clarinete`, `oboe`, `fagot`, `saxo_alto`, `saxo_tenor`, `shakuhachi` |
| Sintes | `lead_cuadrada`, `lead_sierra`, `lead_calliope`, `lead_quintas`, `lead_bajo`, `pad` (= `pad_calido`), `pad_new_age`, `pad_coro`, `pad_halo`, `pad_barrido`, `pad_metalico` |
| Efectos y mundo | `fx_atmosfera`, `fx_cristal`, `fx_brillo`, `fx_ciencia_ficcion`, `sitar`, `koto`, `shamisen`, `banjo`, `gaita`, `taiko`, `timbales`, `golpe_orquesta` |

También vale cualquier número de 0 a 127.

## Componer bien (lo que más se nota)

**Tempo y tonalidad por estilo**

| Estilo | Tempo | Modo y progresiones | Instrumentos |
| --- | --- | --- | --- |
| Aventura alegre, menú | 110–140 | mayor: I–V–vi–IV, I–IV–V–I | `lead_cuadrada` o `flauta`, `marimba`, `bajo`, batería ligera |
| Retro de 8 bits | 130–170 | menor: i–VI–III–VII (Am F C G) | `lead_cuadrada`, `lead_sierra`, `bajo_sinte`; o `--modo chip` |
| Épico, jefe final | 140–170 | menor: i–VI–VII–i, i–iv–V | `cuerdas`, `metales`, `trompa`, `timbales`, `coro`, `golpe_orquesta` |
| Misterio, cueva | 70–95 | menor o frigio (i–bII), acordes `m7`, `sus2` | `pad_halo`, `celesta`, `piano`, poca batería |
| Calma, tienda, granja | 85–105 | mayor: I–vi–IV–V, `maj7`, `add9` | `guitarra_nylon`, `kalimba`, `vibrafono`, `pizzicato` |
| Lo-fi | 70–90, `swing` 0,25 | ii7–V7–Imaj7, `m9`, `maj9` | `piano_electrico`, `bajo`, batería floja con `humanizar` 0,6 |
| Tensión, sigilo | 90–120 | menor, bajo insistente en corcheas, cromatismos | `cuerdas_tremolo`, `bajo_sinte`, `pad_barrido` |
| Victoria (jingle de 2–4 s) | 140+ | mayor, termina en I con nota larga | metales o `lead_cuadrada` + platillo |
| Derrota (jingle) | 70–90 | menor, melodía que baja | `piano`, `cuerdas_lentas` |

**Reglas prácticas**

- La melodía se apoya en notas del acorde en los tiempos fuertes (1 y 3) y usa notas de paso entre medias. Repite un motivo corto (2–4 notas) y varíalo: eso la hace pegadiza.
- Contraste entre secciones: la B cambia algo (acordes, registro más agudo, más batería) y la A vuelve igual.
- Cada pista en su registro y con su ritmo: el bajo en negras o corcheas, el pad en redondas y la melodía con más movimiento. Si dos pistas tocan lo mismo en la misma octava, sobra una.
- La batería empieza simple (bombo en 1 y 3, caja en 2 y 4) y el platillo marca el principio de las secciones. Un redoble (`caja` en semicorcheas) en el último compás anuncia el cambio.
- Equilibrio de `volumen`: melodía 90–100, bajo 85–95, acordes y pads 60–75, arpegios 55–70.
- Bucles de juego: la última nota del bucle debe llevar con naturalidad a la primera (acaba en V o en IV si el bucle empieza en I) y no pongas un final con nota larga.

**Retoques según lo que diga la persona**

| Comentario | Cambio |
| --- | --- |
| más rápido / más lento | `tempo` ±10–20 |
| más épico | `cuerdas` + `metales` doblando la melodía una octava abajo, `timbales`, más `reverb` |
| más alegre | modo mayor, tempo más alto, melodía más aguda y con saltos hacia arriba |
| más triste u oscuro | modo menor, tempo más bajo, registro grave, menos batería |
| muy repetitivo | añade una sección B o variaciones en la melodía de la segunda A |
| la melodía no se oye | sube su `volumen`, baja los pads, sepárala de octava |
| demasiado lleno | quita una pista o haz que el pad toque menos notas |
| más retro | `--modo chip` o instrumentos `lead_cuadrada`/`bajo_sinte` |
| corta al repetirse | `"bucle": true` y revisa que todas las pistas duren lo mismo |
