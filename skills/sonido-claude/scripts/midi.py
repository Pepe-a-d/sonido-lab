"""Notación de canciones de sonido-claude y escritor de MIDI (SMF tipo 1). Solo biblioteca estándar.

Una canción es un JSON con tempo, compás, pistas con partes y una forma (orden de secciones).
La notación está explicada en references/musica.md. Resumen:

  C4:4  nota (C4 = do central) con duración 1 redonda, 2 blanca, 4 negra, 8 corchea, 16, 32
  C#4:8.  puntillo  ·  E4:8t  tresillo  ·  G4:2~ G4:8  ligadura  ·  sin ':' repite la última duración
  r:4   silencio  ·  C4+E4+G4:2  notas juntas  ·  {Am7}:1  acorde por nombre  ·  {Am7}3:1  en octava 3
  @110  fuerza de una nota (C4:8@110)  ·  !p !mp !mf !f !ff  cambian la fuerza a partir de ahí
  |     barra de compás (se comprueba que cada compás dure lo que debe)
  ( ... )x4  repite el grupo 4 veces
  Batería: bombo, caja, charles... (bombo+charles:8) o una rejilla {"pasos": 16, "bombo": "x...x..."}
"""
import math
import random
import re
import struct
import zlib

TPQ = 480  # ticks por negra

NOTAS = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}

ACORDES = {
    "": [0, 4, 7], "maj": [0, 4, 7], "m": [0, 3, 7], "min": [0, 3, 7], "dim": [0, 3, 6],
    "aug": [0, 4, 8], "+": [0, 4, 8], "sus2": [0, 2, 7], "sus4": [0, 5, 7], "5": [0, 7],
    "6": [0, 4, 7, 9], "m6": [0, 3, 7, 9], "7": [0, 4, 7, 10], "maj7": [0, 4, 7, 11],
    "M7": [0, 4, 7, 11], "m7": [0, 3, 7, 10], "m7b5": [0, 3, 6, 10], "dim7": [0, 3, 6, 9],
    "9": [0, 4, 7, 10, 14], "maj9": [0, 4, 7, 11, 14], "m9": [0, 3, 7, 10, 14],
    "add9": [0, 4, 7, 14], "madd9": [0, 3, 7, 14], "7sus4": [0, 5, 7, 10],
}

DINAMICAS = {"ppp": 25, "pp": 35, "p": 50, "mp": 65, "mf": 80, "f": 95, "ff": 110, "fff": 125}

BATERIA = {
    "bombo": 36, "kick": 36, "bombo2": 35, "caja": 38, "snare": 38, "caja2": 40, "aro": 37,
    "rim": 37, "palmas": 39, "clap": 39, "charles": 42, "hat": 42, "hh": 42, "charles_pedal": 44,
    "charles_abierto": 46, "hat_abierto": 46, "oh": 46, "tom_grave": 45, "tom_medio": 47,
    "tom_agudo": 50, "tom_suelo": 41, "platillo": 49, "crash": 49, "platillo2": 57, "ride": 51,
    "campana_ride": 53, "china": 52, "splash": 55, "pandereta": 54, "tambourine": 54,
    "cencerro": 56, "cowbell": 56, "shaker": 70, "maracas": 70, "triangulo": 81,
    "triangulo_abierto": 81, "bongo_agudo": 60, "bongo_grave": 61, "conga_agudo": 62,
    "conga": 63, "conga_grave": 64, "timbal_agudo": 65, "timbal_grave": 66, "claves": 75,
    "bloque": 76, "guiro": 73,
}

INSTRUMENTOS = {
    "piano": 0, "piano_brillante": 1, "piano_electrico": 4, "piano_electrico2": 5, "clave": 6,
    "clavecin": 6, "celesta": 8, "glockenspiel": 9, "caja_musica": 10, "vibrafono": 11,
    "marimba": 12, "xilofono": 13, "campanas": 14, "dulcimer": 15, "organo": 16,
    "organo_percusivo": 17, "organo_rock": 18, "organo_iglesia": 19, "acordeon": 21,
    "armonica": 22, "guitarra_nylon": 24, "guitarra_acero": 25, "guitarra_jazz": 26,
    "guitarra_limpia": 27, "guitarra_muteada": 28, "guitarra_saturada": 29,
    "guitarra_distorsion": 30, "contrabajo": 32, "bajo": 33, "bajo_electrico": 33,
    "bajo_puado": 34, "bajo_sin_trastes": 35, "bajo_slap": 36, "bajo_sinte": 38,
    "bajo_sinte2": 39, "violin": 40, "viola": 41, "violonchelo": 42, "chelo": 42,
    "contrabajo_arco": 43, "cuerdas_tremolo": 44, "pizzicato": 45, "arpa": 46, "timbales": 47,
    "cuerdas": 48, "cuerdas_lentas": 49, "cuerdas_sinte": 50, "coro": 52, "voz_oh": 53,
    "voz_sinte": 54, "golpe_orquesta": 55, "trompeta": 56, "trombon": 57, "tuba": 58,
    "trompeta_sordina": 59, "trompa": 60, "metales": 61, "metales_sinte": 62, "saxo_soprano": 64,
    "saxo_alto": 65, "saxo": 65, "saxo_tenor": 66, "saxo_baritono": 67, "oboe": 68,
    "corno_ingles": 69, "fagot": 70, "clarinete": 71, "flautin": 72, "flauta": 73,
    "flauta_dulce": 74, "flauta_pan": 75, "botella": 76, "shakuhachi": 77, "silbido": 78,
    "ocarina": 79, "lead_cuadrada": 80, "lead_sierra": 81, "lead_calliope": 82,
    "lead_chiff": 83, "lead_charango": 84, "lead_voz": 85, "lead_quintas": 86,
    "lead_bajo": 87, "pad_new_age": 88, "pad": 89, "pad_calido": 89, "pad_polisinte": 90,
    "pad_coro": 91, "pad_arco": 92, "pad_metalico": 93, "pad_halo": 94, "pad_barrido": 95,
    "fx_lluvia": 96, "fx_banda_sonora": 97, "fx_cristal": 98, "fx_atmosfera": 99,
    "fx_brillo": 100, "fx_duendes": 101, "fx_ecos": 102, "fx_ciencia_ficcion": 103,
    "sitar": 104, "banjo": 105, "shamisen": 106, "koto": 107, "kalimba": 108, "gaita": 109,
    "violin_folk": 110, "shanai": 111, "campanilla": 112, "agogo": 113, "steel_drum": 114,
    "caja_madera": 115, "taiko": 116, "tom_melodico": 117, "tambor_sinte": 118,
    "platillo_reverso": 119,
}


class ErrorNotacion(ValueError):
    pass


def instrumento(valor):
    if isinstance(valor, int):
        return max(0, min(127, valor))
    clave = str(valor).strip().lower().replace(" ", "_")
    if clave.isdigit():
        return int(clave)
    if clave not in INSTRUMENTOS:
        raise ErrorNotacion(f"instrumento desconocido: {valor}. Usa un número General MIDI (0-127) "
                            f"o un nombre de la tabla de references/musica.md")
    return INSTRUMENTOS[clave]


def nota_midi(texto):
    m = re.fullmatch(r"([A-Ga-g])(##|bb|#|b)?(-?\d)", texto)
    if not m:
        raise ErrorNotacion(f"nota no válida: '{texto}' (ejemplos: C4, F#3, Bb5)")
    letra, alt, octava = m.groups()
    v = NOTAS[letra.upper()] + {"#": 1, "##": 2, "b": -1, "bb": -2, None: 0}[alt] + 12 * (int(octava) + 1)
    if not 0 <= v <= 127:
        raise ErrorNotacion(f"nota fuera de rango: {texto}")
    return v


def acorde(texto, octava_def):
    m = re.fullmatch(r"\{([A-Ga-g])(#|b)?([^}/]*)\}(-?\d)?", texto)
    if not m:
        raise ErrorNotacion(f"acorde no válido: '{texto}' (ejemplos: {{Am}}, {{F#m7}}3, {{Cmaj7}})")
    letra, alt, calidad, octava = m.groups()
    if calidad not in ACORDES:
        raise ErrorNotacion(f"tipo de acorde desconocido en {texto}: '{calidad}'. "
                            f"Disponibles: {', '.join(k or '(mayor)' for k in ACORDES)}")
    raiz = NOTAS[letra.upper()] + {"#": 1, "b": -1, None: 0}[alt] + 12 * (int(octava if octava else octava_def) + 1)
    return [raiz + i for i in ACORDES[calidad]]


def duracion_ticks(texto):
    m = re.fullmatch(r"(1|2|4|8|16|32|64)(\.{0,2})(t?)", texto)
    if not m:
        raise ErrorNotacion(f"duración no válida: ':{texto}' (usa 1, 2, 4, 8, 16, 32, con '.' o 't')")
    base, puntos, tres = m.groups()
    d = TPQ * 4 / int(base)
    d *= {"": 1.0, ".": 1.5, "..": 1.75}[puntos]
    if tres:
        d *= 2.0 / 3.0
    return int(round(d))


def expandir_grupos(texto):
    """( ... )xN -> el contenido repetido N veces (admite grupos anidados)."""
    patron = re.compile(r"\(([^()]*)\)\s*[xX×](\d+)")
    for _ in range(100):
        nuevo = patron.sub(lambda m: " ".join([m.group(1)] * int(m.group(2))), texto)
        if nuevo == texto:
            break
        texto = nuevo
    if "(" in texto or ")" in texto:
        raise ErrorNotacion("paréntesis sin cerrar o sin 'xN' detrás: escribe (C4:8 E4:8)x2")
    return texto


def compas_ticks(compas):
    num, den = compas
    return int(TPQ * 4 * num / den)


def parsear_parte(texto, bateria=False, octava_acordes=4, fuerza=90, compas=(4, 4), donde=""):
    """Convierte una parte escrita en notación en (eventos, longitud_ticks, avisos).

    eventos: lista de (inicio, duración, nota_midi, fuerza)
    """
    if isinstance(texto, list):
        texto = " ".join(texto)
    texto = expandir_grupos(str(texto))
    avisos = []
    eventos = []
    t = 0
    dur = TPQ
    vel = fuerza
    ligadas = {}  # nota -> índice del evento abierto por una ligadura
    largo_compas = compas_ticks(compas)
    inicio_compas = 0
    n_compas = 1

    for crudo in texto.replace("|", " | ").split():
        if crudo == "|":
            largo = t - inicio_compas
            if largo != largo_compas:
                avisos.append(f"{donde} compás {n_compas}: dura {largo / TPQ:g} negras y debería durar "
                              f"{largo_compas / TPQ:g}")
            inicio_compas = t
            n_compas += 1
            continue
        if crudo.startswith("!"):
            if crudo[1:] not in DINAMICAS:
                raise ErrorNotacion(f"{donde} dinámica desconocida {crudo} (usa !p !mp !mf !f !ff)")
            vel = DINAMICAS[crudo[1:]]
            continue
        m = re.fullmatch(r"([^:@~]+)(?::([^@~]+))?(?:@(\d+))?(~?)", crudo)
        if not m:
            raise ErrorNotacion(f"{donde} no entiendo '{crudo}'")
        cuerpo, d_txt, v_txt, liga = m.groups()
        try:
            if d_txt:
                dur = duracion_ticks(d_txt)
            v = int(v_txt) if v_txt else vel
            if cuerpo in ("r", "-", "s", "silencio"):
                notas = []
            elif bateria:
                notas = []
                for nombre in cuerpo.split("+"):
                    nombre = nombre.lower()
                    if nombre.isdigit():
                        notas.append(int(nombre))
                    elif nombre in BATERIA:
                        notas.append(BATERIA[nombre])
                    else:
                        raise ErrorNotacion(f"pieza de batería desconocida: {nombre}")
            elif cuerpo.startswith("{"):
                notas = acorde(cuerpo, octava_acordes)
            else:
                notas = [nota_midi(x) for x in cuerpo.split("+")]
        except ErrorNotacion as e:
            raise ErrorNotacion(f"{donde} '{crudo}': {e}") from None

        nuevas_ligadas = {}
        for nm in notas:
            if nm in ligadas:  # continúa una nota ligada
                i = ligadas[nm]
                ini, d0, _, v0 = eventos[i]
                eventos[i] = (ini, d0 + dur, nm, v0)
            else:
                eventos.append((t, dur, nm, max(1, min(127, v))))
                i = len(eventos) - 1
            if liga:
                nuevas_ligadas[nm] = i
        ligadas = nuevas_ligadas
        t += dur

    if t > inicio_compas and "|" in texto:
        largo = t - inicio_compas
        if largo != largo_compas:
            avisos.append(f"{donde} compás {n_compas}: dura {largo / TPQ:g} negras y debería durar "
                          f"{largo_compas / TPQ:g}")
    return eventos, t, avisos


def parsear_rejilla(rejilla, compas=(4, 4), donde=""):
    """Rejilla de batería: {"pasos": 16, "bombo": "x...x...", "caja": "....x..."}.

    x = golpe normal, X = acento, o = suave, . o - = nada. Espacios y | se ignoran.
    `pasos` es el número de pasos por compás (16 = semicorcheas en 4/4).
    """
    pasos = int(rejilla.get("pasos", 16))
    paso_ticks = compas_ticks(compas) / pasos
    filas = {}
    avisos = []
    for pieza, patron in rejilla.items():
        if pieza in ("pasos", "fuerza"):
            continue
        p = expandir_grupos(str(patron)).replace(" ", "").replace("|", "")
        if pieza.lower() not in BATERIA and not pieza.isdigit():
            raise ErrorNotacion(f"{donde} pieza de batería desconocida: {pieza}")
        if re.search(r"[^xXo.\-]", p):
            raise ErrorNotacion(f"{donde} '{pieza}': usa solo x, X, o, . o - en la rejilla")
        filas[pieza] = p
    if not filas:
        return [], 0, avisos
    largo = max(len(p) for p in filas.values())
    eventos = []
    base = int(rejilla.get("fuerza", 95))
    for pieza, p in filas.items():
        if largo % len(p):
            avisos.append(f"{donde} la fila '{pieza}' tiene {len(p)} pasos y la más larga {largo}: no encaja")
        nota = int(pieza) if pieza.isdigit() else BATERIA[pieza.lower()]
        for k in range(largo):
            ch = p[k % len(p)]
            if ch in ".-":
                continue
            v = {"x": base, "X": min(127, base + 25), "o": max(1, base - 40)}[ch]
            eventos.append((int(round(k * paso_ticks)), int(round(paso_ticks)), nota, v))
    if largo % pasos:
        avisos.append(f"{donde} la rejilla tiene {largo} pasos, que no son compases completos de {pasos}")
    return eventos, int(round(largo * paso_ticks)), avisos


# ---------------------------------------------------------------- canción completa

def construir(cancion):
    """Lee una canción (dict) y devuelve un dict con pistas de eventos absolutos, longitud y avisos."""
    tempo = float(cancion.get("tempo", 120))
    compas = tuple(cancion.get("compas", [4, 4]))
    pistas_in = cancion.get("pistas") or []
    if not pistas_in:
        raise ErrorNotacion("la canción no tiene pistas")
    forma = cancion.get("forma")
    nombres_partes = []
    for p in pistas_in:
        for k in (p.get("partes") or {}):
            if k not in nombres_partes:
                nombres_partes.append(k)
    if not forma:
        forma = nombres_partes
    avisos = []
    desconocidas = [s for s in forma if s not in nombres_partes]
    if desconocidas:
        raise ErrorNotacion(f"la forma usa secciones que ninguna pista tiene: {', '.join(desconocidas)}")

    # parsear cada parte una vez
    parseadas = []
    for idx, p in enumerate(pistas_in):
        nombre = p.get("nombre", f"pista{idx + 1}")
        bat = bool(p.get("bateria", False))
        res = {}
        for sec, contenido in (p.get("partes") or {}).items():
            donde = f"[{nombre} / {sec}]"
            if isinstance(contenido, dict):
                if not bat:
                    raise ErrorNotacion(f"{donde} las rejillas solo valen en pistas con \"bateria\": true")
                ev, largo, av = parsear_rejilla(contenido, compas, donde)
            else:
                ev, largo, av = parsear_parte(contenido, bat, int(p.get("octava_acordes", 4)),
                                              int(p.get("fuerza", 90)), compas, donde)
            avisos += av
            res[sec] = (ev, largo)
        parseadas.append(res)

    # montar las secciones en orden; las partes más cortas se repiten si caben un número exacto de veces
    pistas_ev = [[] for _ in pistas_in]
    t = 0
    secciones = []
    for sec in forma:
        largos = [r[sec][1] for r in parseadas if sec in r and r[sec][1] > 0]
        largo_sec = max(largos) if largos else 0
        if largo_sec == 0:
            avisos.append(f"la sección {sec} está vacía")
            continue
        for i, r in enumerate(parseadas):
            if sec not in r:
                continue
            ev, largo = r[sec]
            if largo <= 0:
                continue
            nombre = pistas_in[i].get("nombre", f"pista{i + 1}")
            if largo_sec % largo:
                avisos.append(f"[{nombre} / {sec}] dura {largo / TPQ:g} negras y la sección "
                              f"{largo_sec / TPQ:g}: queda en silencio el final")
                veces = 1
            else:
                veces = largo_sec // largo
            for k in range(veces):
                for ini, d, n, v in ev:
                    pistas_ev[i].append((t + k * largo + ini, d, n, v))
        secciones.append({"seccion": sec, "inicio_s": round(t / TPQ * 60 / tempo, 3),
                          "compases": round(largo_sec / compas_ticks(compas), 2)})
        t += largo_sec

    # swing y humanizar
    swing = float(cancion.get("swing", 0.0))
    unidad = TPQ // 2 if int(cancion.get("swing_nota", 8)) == 8 else TPQ // 4
    humano = float(cancion.get("humanizar", 0.0))
    rng = random.Random(zlib.crc32(str(cancion.get("titulo", "cancion")).encode()))
    for i, evs in enumerate(pistas_ev):
        nuevos = []
        for ini, d, n, v in evs:
            if swing and ini % (2 * unidad) == unidad:
                ini += int(swing * unidad)
            if humano:
                ini = max(0, ini + int(rng.uniform(-10, 10) * humano))
                v = max(1, min(127, v + int(rng.uniform(-10, 10) * humano)))
            nuevos.append((ini, d, n, v))
        pistas_ev[i] = sorted(nuevos)

    return {"tempo": tempo, "compas": compas, "pistas": pistas_in, "eventos": pistas_ev,
            "largo_ticks": t, "segundos": t / TPQ * 60 / tempo, "secciones": secciones,
            "avisos": avisos}


# ---------------------------------------------------------------- escritura SMF

def _vlq(n):
    b = [n & 0x7F]
    n >>= 7
    while n:
        b.append((n & 0x7F) | 0x80)
        n >>= 7
    return bytes(reversed(b))


def _pista(eventos):
    """eventos: lista de (tick, prioridad, bytes). Devuelve el bloque MTrk."""
    eventos.sort(key=lambda e: (e[0], e[1]))
    datos = bytearray()
    ultimo = 0
    for tick, _, b in eventos:
        datos += _vlq(tick - ultimo) + b
        ultimo = tick
    return b"MTrk" + struct.pack(">I", len(datos)) + bytes(datos)


def escribir_midi(construida, ruta, cola_s=2.0):
    """Escribe la canción construida como MIDI tipo 1. Devuelve la lista de canales usados."""
    tempo = construida["tempo"]
    num, den = construida["compas"]
    fin = construida["largo_ticks"] + int(cola_s * tempo / 60 * TPQ)
    us = int(round(60_000_000 / tempo))
    meta = [(0, 0, b"\xff\x51\x03" + us.to_bytes(3, "big")),
            (0, 0, bytes([0xFF, 0x58, 0x04, num, int(math.log2(den)), 24, 8])),
            (fin, 9, b"\xff\x2f\x00")]
    bloques = [_pista(meta)]
    canales = []
    libre = 0
    for p, evs in zip(construida["pistas"], construida["eventos"]):
        if p.get("bateria"):
            ch = 9
        else:
            if libre == 9:
                libre += 1
            if libre > 15:
                raise ErrorNotacion("demasiadas pistas melódicas (máximo 15)")
            ch = libre
            libre += 1
        canales.append(ch)
        nombre = str(p.get("nombre", "pista")).encode("utf-8")[:60]
        ev = [(0, 0, b"\xff\x03" + _vlq(len(nombre)) + nombre)]
        if not p.get("bateria"):
            ev.append((0, 1, bytes([0xC0 | ch, instrumento(p.get("instrumento", 0))])))
        ev.append((0, 1, bytes([0xB0 | ch, 7, max(0, min(127, int(p.get("volumen", 100))))])))
        pan = int(round(64 + 63 * max(-1.0, min(1.0, float(p.get("pan", 0))))))
        ev.append((0, 1, bytes([0xB0 | ch, 10, pan])))
        ev.append((0, 1, bytes([0xB0 | ch, 91, max(0, min(127, int(p.get("reverb", 40))))])))
        ev.append((0, 1, bytes([0xB0 | ch, 93, max(0, min(127, int(p.get("chorus", 0))))])))
        art = float(p.get("articulacion", 0.92))
        for ini, d, n, v in evs:
            larga = max(1, int(d * art)) if not p.get("bateria") else max(1, min(d, TPQ // 4))
            ev.append((ini, 3, bytes([0x90 | ch, n, v])))
            ev.append((ini + larga, 2, bytes([0x80 | ch, n, 0])))
        ev.append((fin, 9, b"\xff\x2f\x00"))
        bloques.append(_pista(ev))
    cab = b"MThd" + struct.pack(">IHHH", 6, 1, len(bloques), TPQ)
    with open(ruta, "wb") as f:
        f.write(cab + b"".join(bloques))
    return canales
