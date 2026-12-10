# Modo realista: orquesta grabada y efectos por capas

Instalación y elección del modelo de IA según el equipo: `references/realista-ia.md`.
`$PY` es el Python del entorno realista (`~/.cache/sonido-lab/venv/bin/python`; en Windows
`%LOCALAPPDATA%\sonido-lab\venv\Scripts\python.exe`).

## Fuentes (todas gratis y con licencia que permite usarlas en un juego)

| Biblioteca | Qué trae | Licencia |
| --- | --- | --- |
| Versilian VSCO 2 Community Edition | orquesta de cámara: cuerdas, metales, maderas, arpa, timbales, percusión | CC0 |
| Versilian Community Sample Library (VCSL) | arpa celta, laúd (strumstick), flauta dulce, ocarina, campanas, platos, tambores de marco, yunque, copas de cristal | CC0 |
| Kenney RPG Audio | foley de RPG: puertas, crujidos, monedas, cuchillos, tela, libros, pasos | CC0 |
| Kenney Impact Sounds | golpes de metal, madera, cristal, piedra, puñetazos; pasos en piedra, madera, hierba, nieve | CC0 |
| Stable Audio 3 small (IA local) | lo que no esté grabado: magia, criaturas, líquidos, ambientes | Stability AI Community License (gratis por debajo de 1 M$ de ingresos al año) |

`descargar.py` baja solo las carpetas del catálogo (`scripts/realista/catalogo.json`) y las guarda en FLAC:
~310 MB. Cada efecto y cada música dejan un `<nombre>.fuentes.json` con la procedencia de cada capa:
dáselo a la persona para los créditos (CC0 no obliga, pero se agradece).

## Música: `musica.py --modo orquesta`

Instrumentos (`"realista": "nombre:técnica"`; sin técnica = `sus`, sostenida):

| Nombre | Técnicas | Rango real |
| --- | --- | --- |
| `violines` | `sus`, `spic` (spiccato), `trem`, `pizz` | G3–D6 |
| `violas` | `sus`, `spic`, `trem`, `pizz` | C3–D6 |
| `chelos` | `sus`, `spic`, `trem`, `pizz` | C2–F5 |
| `contrabajo` | `sus`, `spic`, `pizz` | E1–B3 |
| `arpa` | — | E1–F7 |
| `trompas` | `sus`, `stac` | A1–F5 |
| `trombon`, `tuba`, `trompeta` | `sus`, `stac` | A#1–F4, F1–D4, F3–C6 |
| `flauta` | `sus`, `stac` | C4–C7 |
| `oboe` | — | A#3–F6 |
| `timbales` | — (afinación medida) | F2–G#3 |
| `glockenspiel` | — | G5–C8 |
| `arpa_celta`, `laud`, `flauta_dulce`, `ocarina`, `campanas_mano` | (`flauta_dulce:stac`) | C2–G#6, D3–A5, F4–E6, A4–C6, C4–C7 |

Si una pista no lleva `realista`, se traduce su instrumento General MIDI (`cuerdas` → violines, `trompa` →
trompas, `pizzicato` → violines:pizz, `guitarra_nylon` → laúd...). Los que no tienen versión grabada (pianos,
sintes, guitarras eléctricas) dan error: pon `realista` a mano. La batería usa bombo de concierto, caja, platos,
gong (`china`), tambores de marco (`tom_suelo`, `tom_grave`, `tom_medio`, `tom_agudo`), yunque (`cencerro`),
pandereta, triángulo y shaker.

Opciones propias del modo: `"sala"` en la canción (0–1, cuánta reverb de sala llega a la mezcla; 0,45 combate,
0,6 exploración), y por pista `"ganancia_db"` cuando `volumen: 127` no basta (los timbales suelen pedir +12 dB) y
`"relajacion"` (s de caída al soltar la nota).

Lo que hace el sampler: elige el sample más cercano en tono, la capa de dinámica según la fuerza, alterna tomas,
transpone remuestreando, aplica la articulación con una caída natural, panoramiza (cada instrumento tiene su sitio
de orquesta por defecto) y manda cada pista a una reverb de sala por convolución sin graves. Cada instrumento está
nivelado a la misma referencia, así que `volumen` significa lo mismo en todos. La octava de cada librería se
calibra midiendo el tono real de las grabaciones (en VSCO, flauta y oboe están nombrados un tritono desplazados).

Escribir para orquesta (lo que más se nota):
- **Melodía delante**: una madera (flauta, oboe) o un metal (trompas, trompetas) 6–8 dB por encima de cada
  instrumento del acompañamiento. En la práctica: melodía a 100–127 y acompañamiento a 35–60. Comprueba en el
  espectrograma que la línea de la melodía se ve por encima de la masa.
- **Cuerdas sostenidas** con `articulacion: 1` y redondas o blancas; las corcheas rápidas en `spic`.
- **Combate**: ostinato de chelos `spic` (grupos 3+3+2 con acentos `@`), violines `spic` en semicorcheas,
  trompas con la melodía, trombones y tuba en golpes cortos, timbales en la parte fuerte, tambores de marco y bombo
  de concierto. 130–150 bpm, tonalidad menor.
- **Exploración**: arpa (celta) arpegiando, cuerdas en redondas, melodía en flauta y luego en oboe, trompas suaves
  en la segunda sección, percusión mínima. 70–90 bpm.
- Para bucles exactos: compases × 60 / tempo × 4 = segundos (20 compases a 80 bpm = 60 s; 36 a 144 = 60 s).
- La música orquestal sale oscura comparada con la sintética (brillo 500–900 Hz es normal). Si queda por debajo
  de ~400 Hz, sobran graves: baja chelos, contrabajo y arpa grave.

## Efectos: `disenar.py`

```bash
$PY <skill>/scripts/realista/disenar.py --buscar "door|creak|coin"      # qué hay grabado
$PY <skill>/scripts/realista/ia.py "Huge monster roar" --segundos 3.5 --semillas 1-4 -o candidatos/
python3 <skill>/scripts/revisar.py candidatos/*.wav                    # elige la mejor semilla
$PY <skill>/scripts/realista/disenar.py efectos.json -o sonidos/efectos --formatos wav,mp3,ogg
```

Receta (un objeto o una lista):

```json
{"nombre": "choque_escudo",
 "capas": [
  {"fuente": "kenney_impact:impactMetal_heavy_001"},
  {"fuente": "kenney_impact:impactWood_heavy_000", "db": -6, "tono": -2},
  {"fuente": "vcsl:Anvil_Hit2_v2_rr1_Mid", "db": -5, "filtro": {"pasaaltos": 1500}, "fundido": [0, 0.7]},
  {"ia": "Huge monster roar", "segundos": 3.5, "semilla": 1, "inicio": 0.2, "db": -8}],
 "sala": {"segundos": 0.9, "mezcla": 0.15}}
```

| Clave de capa | Qué hace |
| --- | --- |
| `fuente` | `biblioteca:archivo` (sin extensión, como sale en `--buscar`) o la ruta a un audio propio |
| `ia`, `segundos`, `semilla`, `cfg`, `negativo` | capa generada por la IA local (queda en caché: misma descripción y semilla = mismo audio) |
| `inicio` | segundo de la mezcla en el que entra |
| `db`, `pan` | nivel y panorama (-1 a 1) |
| `tono` | semitonos; también cambia la duración (−3 = más grande y lento, +12 = brillo y prisa) |
| `recorte` | `[desde, hasta]` en s de la fuente (sin él se quitan solos los silencios) |
| `fundido` | `[entrada, salida]` en s |
| `filtro` | `{"pasaaltos": Hz, "pasabajos": Hz}` |
| `reverso` | al revés (subidas mágicas a partir de un golpe de plato) |
| `repetir` | `{"veces", "cada", "tono_azar", "db_azar", "tiempo_azar"}`: pasos, monedas, ráfagas |

En la receta: `sala` (reverb de sala por convolución), `pico_db` (-1 por defecto), `pasaaltos` (35 Hz),
`fundido_final`. El resultado se recorta en los extremos, se normaliza a pico y se limita a -1 dBTP.

Qué fuente para cada efecto (probado en el ejemplo de fantasía, `ejemplos/fantasia/efectos.json`):

| Efecto | Mejor fuente | Truco |
| --- | --- | --- |
| espada (desenvainar) | `kenney_rpg:drawKnife*` a −3 semitonos | yunque +12 con pasaaltos 2,5 kHz, muy bajo, para el brillo del acero |
| choque de escudo / armadura | `impactMetal_heavy` + `impactPlate_heavy` + `impactWood_heavy` | yunque con pasaaltos 1,5 kHz; el bombo, como mucho a −18 dB o se come el metal |
| golpe, maza, caída | `impactPunch_heavy` + `impactMining` + bombo recortado | un plato corto con pasaaltos para el chasquido |
| pasos en piedra | `footstep_concrete_*` uno por capa, cada 0,45 s | `sala` 1,3 s / 0,28 para pasillo de piedra |
| puerta de madera | `metalLatch` + `creak*` (−4/−6) + `doorOpen_2` | |
| monedas | `handleCoins` + `handleCoins2` | |
| flecha | cuerda (`knifeSlice` −5 con pasabajos) + silbido de IA recortado a 0,45 s con fundidos + `impactWood_heavy` | |
| hechizo | IA ("Magic spell cast, shimmering sparkles...") + `BellTree_Stroke` + copa de cristal +12 | |
| poción | `impactGlass_light` + IA de burbujas con pasaaltos + IA de beber + copa/árbol de campanas al final | |
| rugido, criatura | IA ("Huge monster roar, deep growling dragon roar") + la misma capa −4 semitonos con pasabajos | |

## La IA local: qué esperar

- Va bien en **texturas**: magia y destellos, rugidos y gruñidos, burbujas y líquidos, viento, ambientes.
- Va mal en **sonidos concretos con brillo**: una espada, una moneda o un choque de metal salen como un retumbe
  grave sin agudos (en el informe: graves > 70 %, brillo < 400 Hz). Para esos, grabaciones.
- Describe en inglés, como un catálogo de efectos: objeto + acción + carácter ("Large monster roar, deep growling
  dragon roar"). Añadir "fantasy game sound effect" ayuda en magia.
- `--cfg 3` sigue mejor la descripción que el valor del runtime (1). Genera 3–4 semillas y elige mirando la hoja:
  el informe de cada candidato (brillo, energía) descarta rápido los que no son.
- Los silbidos ("whoosh") salen como ruido continuo: recorta un trozo y dale fundidos de entrada y salida.
- En un Mac M2 de 8 GB cada efecto de 3 s tarda ~4–6 s.
