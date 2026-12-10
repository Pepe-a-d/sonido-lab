"""Música de sonido-lab: canción JSON -> MIDI -> WAV (orquesta grabada, FluidSynth + SoundFont, o chip) -> MP3/OGG.

Uso:
  python3 musica.py cancion.json -o sonidos/musica --formatos wav,mp3
  python3 musica.py cancion.json --modo orquesta      (modo realista: samples grabados de VSCO 2 / VCSL)
  python3 musica.py cancion.json --modo chip          (8 bits, sin FluidSynth)
  python3 musica.py cancion.json --solo-midi          (solo el .mid, para abrirlo en GarageBand)

Opciones de la canción que cambian el render: "bucle": true (bucle sin cortes para juegos),
"lufs": -14 (sonoridad final). La notación está en references/musica.md.
"""
import argparse
import json
import math
import os
import sys
from array import array
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import midi  # noqa: E402
from comun import (SR, buscar, convertir, correr, dir_cache, escribir_wav, leer_json,  # noqa: E402
                   leer_wav, limitar_pico_real, normalizar_lufs, normalizar_pico, python_realista)

SF2_NOMBRE = "GeneralUser-GS.sf2"


def buscar_sf2(explicito=None):
    for c in (explicito, os.environ.get("SONIDO_SF2"), dir_cache() / SF2_NOMBRE):
        if c and Path(c).is_file():
            return Path(c)
    return None


# ---------------------------------------------------------------- render con FluidSynth

def render_fluidsynth(ruta_mid, ruta_wav, sf2, ganancia=0.6):
    fs = buscar("fluidsynth")
    cmd = [fs, "-ni", "-g", str(ganancia), "-r", str(SR), "-F", str(ruta_wav), "-T", "wav",
           "-O", "s16", str(sf2), str(ruta_mid)]
    cod, out, err = correr(cmd)
    if cod != 0 or not Path(ruta_wav).exists():
        raise RuntimeError(f"FluidSynth falló: {(err or out.decode(errors='replace')).strip()[-400:]}")


# ---------------------------------------------------------------- render chip (sin dependencias)

def perfil_chip(programa):
    """Capa de efectos.py que imita cada familia General MIDI con ondas de 8 bits."""
    if programa < 8:  # pianos
        return {"onda": "pulso", "ciclo": 0.25, "env": {"a": 0.003, "d": 0.35, "s": 0.35, "r": 0.15}}
    if programa < 16:  # percusión cromática (celesta, marimba...)
        return {"onda": "seno", "env": {"a": 0.002, "d": 0.45, "s": 0.0, "r": 0.2, "curva": 3}}
    if programa < 24:  # órganos
        return {"onda": "cuadrada", "env": {"a": 0.01, "d": 0.05, "s": 0.8, "r": 0.08},
                "filtro": {"tipo": "paso_bajo", "corte": 3500}}
    if programa < 32:  # guitarras
        return {"onda": "pulso", "ciclo": 0.125, "env": {"a": 0.002, "d": 0.3, "s": 0.25, "r": 0.1}}
    if programa < 40:  # bajos
        return {"onda": "triangulo", "env": {"a": 0.004, "d": 0.12, "s": 0.75, "r": 0.06}}
    if programa < 56:  # cuerdas, coros
        return {"onda": "sierra", "env": {"a": 0.08, "d": 0.2, "s": 0.8, "r": 0.25},
                "filtro": {"tipo": "paso_bajo", "corte": 2500}}
    if programa < 64:  # metales
        return {"onda": "sierra", "env": {"a": 0.03, "d": 0.1, "s": 0.75, "r": 0.1},
                "filtro": {"tipo": "paso_bajo", "corte": 3200}}
    if programa < 72:  # lengüetas
        return {"onda": "cuadrada", "env": {"a": 0.02, "d": 0.1, "s": 0.75, "r": 0.08},
                "filtro": {"tipo": "paso_bajo", "corte": 2500}}
    if programa < 80:  # flautas
        return {"onda": "triangulo", "vibrato": {"prof": 0.15, "vel": 5, "retardo": 0.15},
                "env": {"a": 0.03, "d": 0.1, "s": 0.8, "r": 0.1}}
    if programa == 81:
        return {"onda": "sierra", "env": {"a": 0.005, "d": 0.1, "s": 0.7, "r": 0.08},
                "filtro": {"tipo": "paso_bajo", "corte": 5000}}
    if programa < 88:  # leads
        return {"onda": "cuadrada", "env": {"a": 0.005, "d": 0.08, "s": 0.7, "r": 0.06}}
    if programa < 96:  # pads
        return {"onda": "sierra", "env": {"a": 0.25, "d": 0.3, "s": 0.7, "r": 0.5},
                "filtro": {"tipo": "paso_bajo", "corte": 1800}}
    return {"onda": "seno", "env": {"a": 0.005, "d": 0.2, "s": 0.5, "r": 0.15}}


BATERIA_CHIP = {
    35: ("bat_bombo", 0.9), 36: ("bat_bombo", 1.0), 37: ("bat_caja", 1.4), 38: ("bat_caja", 1.0),
    39: ("bat_palmas", 1.0), 40: ("bat_caja", 1.1), 41: ("bat_tom", 0.6), 42: ("bat_charles", 1.0),
    43: ("bat_tom", 0.7), 44: ("bat_charles", 0.9), 45: ("bat_tom", 0.8), 46: ("bat_charles_abierto", 1.0),
    47: ("bat_tom", 1.0), 48: ("bat_tom", 1.15), 49: ("bat_platillo", 1.0), 50: ("bat_tom", 1.3),
    51: ("bat_charles_abierto", 1.2), 52: ("bat_platillo", 0.8), 53: ("bat_charles", 1.3),
    55: ("bat_platillo", 1.3), 57: ("bat_platillo", 0.9),
}


def render_chip(construida, ruta_wav, cola_s=1.5):
    import efectos  # import tardío: solo hace falta en este modo
    presets = efectos.cargar_presets()
    tempo = construida["tempo"]
    seg_tick = 60.0 / tempo / midi.TPQ
    total = int((construida["segundos"] + cola_s) * SR)
    izq = array("d", bytes(8 * total))
    der = array("d", bytes(8 * total))
    cache = {}
    for p, evs in zip(construida["pistas"], construida["eventos"]):
        bat = bool(p.get("bateria"))
        vol = max(0, min(127, int(p.get("volumen", 100)))) / 127.0
        pan = max(-1.0, min(1.0, float(p.get("pan", 0))))
        gi = math.cos((pan + 1) * math.pi / 4) * 1.414
        gd = math.sin((pan + 1) * math.pi / 4) * 1.414
        art = float(p.get("articulacion", 0.92))
        plantilla = None if bat else {**perfil_chip(midi.instrumento(p.get("instrumento", 0))), **(p.get("chip") or {})}
        for ini, d, n, v in evs:
            if bat:
                nombre, tono = BATERIA_CHIP.get(n, ("bat_charles", 1.2))
                clave = ("bat", nombre, tono)
                if clave not in cache:
                    receta = efectos.transformar(presets[nombre], tono=tono)
                    cache[clave] = efectos.render_receta(receta, normalizar=True)
                buf = cache[clave]
                g = 0.55
            else:
                dur = max(0.02, d * art * seg_tick)
                clave = ("nota", id(plantilla), n, round(dur, 3))
                if clave not in cache:
                    capa = json.loads(json.dumps(plantilla))
                    env = capa.setdefault("env", {})
                    capa["freq"] = 440.0 * 2 ** ((n - 69) / 12)
                    capa["dur"] = dur + float(env.get("r", 0.1))
                    cache[clave] = efectos.render_capa(capa, SR)
                buf = cache[clave]
                g = 0.22
            g *= vol * (v / 127.0)
            desde = int(ini * seg_tick * SR)
            hasta = min(total, desde + len(buf))
            a, b = g * gi, g * gd
            for j in range(hasta - desde):
                x = buf[j]
                izq[desde + j] += x * a
                der[desde + j] += x * b
    escribir_wav(ruta_wav, normalizar_pico([izq, der], -1.0))


# ---------------------------------------------------------------- posproceso

def plegar_bucle(ruta_wav, segundos_bucle):
    """Suma la cola (reverb, ecos) al principio y corta en el punto exacto del bucle."""
    canales, sr = leer_wav(ruta_wav)
    n = int(round(segundos_bucle * sr))
    salida = []
    for c in canales:
        cuerpo = array("d", c[:n])
        if len(cuerpo) < n:
            cuerpo.extend([0.0] * (n - len(cuerpo)))
        cola = c[n:]
        for i, x in enumerate(cola[:n]):
            cuerpo[i] += x
        salida.append(cuerpo)
    escribir_wav(ruta_wav, normalizar_pico(salida, -1.0), sr)


def recortar_cola(ruta_wav, segundos_musica, fundido=0.6):
    """Quita el silencio que sobra tras la cola y funde el final."""
    canales, sr = leer_wav(ruta_wav)
    n = len(canales[0])
    p = max(max(abs(x) for x in c) for c in canales) or 1.0
    umbral = p * 10 ** (-60 / 20)
    fin = n
    while fin > int(segundos_musica * sr) and max(abs(c[fin - 1]) for c in canales) < umbral:
        fin -= 1
    fin = min(n, fin + int(0.05 * sr))
    nf = min(int(fundido * sr), max(0, fin - int(segundos_musica * sr)))
    salida = []
    for c in canales:
        c = array("d", c[:fin])
        for j in range(nf):
            c[fin - 1 - j] *= j / nf
        salida.append(c)
    escribir_wav(ruta_wav, salida, sr)


# ---------------------------------------------------------------- principal

def generar(ruta_cancion, salida, modo="auto", formatos=("wav",), sf2=None, solo_midi=False, lufs=None):
    cancion = leer_json(ruta_cancion)
    nombre = cancion.get("nombre") or Path(ruta_cancion).stem
    salida = Path(salida)
    salida.mkdir(parents=True, exist_ok=True)
    try:
        c = midi.construir(cancion)
    except midi.ErrorNotacion as e:
        sys.exit(f"Error en la canción: {e}")
    for a in c["avisos"]:
        print(f"  ⚠ {a}")

    ruta_mid = salida / f"{nombre}.mid"
    bucle = bool(cancion.get("bucle", False))
    cola = 4.0 if bucle else 2.5
    midi.escribir_midi(c, ruta_mid, cola_s=cola)
    print(f"  {ruta_mid.name:<28} {c['segundos']:6.2f} s de música · {len(c['pistas'])} pistas")
    resumen = {"nombre": nombre, "midi": ruta_mid.name, "segundos": round(c["segundos"], 3),
               "secciones": c["secciones"], "avisos": c["avisos"], "bucle": bucle}
    if solo_midi:
        return resumen

    sf = buscar_sf2(sf2)
    if modo == "auto" and cancion.get("realista"):
        modo = "orquesta"
    if modo == "auto":
        modo = "fluidsynth" if (buscar("fluidsynth") and sf) else "chip"
        if modo == "chip":
            print("  (sin FluidSynth o sin SoundFont: uso el modo chip; ejecuta preparar.py para el modo realista)")
    ruta_wav = salida / f"{nombre}.wav"
    if modo == "orquesta":
        py = python_realista()
        if not py:
            sys.exit("Falta el modo realista. Ejecuta: python3 scripts/preparar.py --realista")
        orq = Path(__file__).resolve().parent / "realista" / "orquesta.py"
        cod, out, err = correr([str(py), str(orq), str(ruta_cancion), str(ruta_wav), "--cola", str(cola)])
        if cod != 0:
            sys.exit((err or out.decode("utf-8", "replace")).strip()[-800:])
    elif modo == "fluidsynth":
        if not sf:
            sys.exit("No encuentro el SoundFont. Ejecuta: python3 scripts/preparar.py")
        render_fluidsynth(ruta_mid, ruta_wav, sf, float(cancion.get("ganancia_fluidsynth", 0.6)))
    else:
        render_chip(c, ruta_wav, cola_s=cola)

    if bucle:
        plegar_bucle(ruta_wav, c["segundos"])
    else:
        recortar_cola(ruta_wav, c["segundos"])
    objetivo = float(lufs if lufs is not None else cancion.get("lufs", -14))
    normalizar_lufs(ruta_wav, ruta_wav, lufs=objetivo, tp=-1.5)
    limitar_pico_real(ruta_wav, leer_wav(ruta_wav)[0], -1.0)
    extra = convertir(ruta_wav, formatos)
    if "wav" not in formatos and extra:
        ruta_wav.unlink()
    resumen.update({"modo": modo, "archivos": [ruta_wav.name] * ("wav" in formatos) + [x.name for x in extra]})
    for a in resumen["archivos"]:
        print(f"  {a}")
    with open(salida / f"{nombre}.resumen.json", "w", encoding="utf-8") as f:
        json.dump(resumen, f, ensure_ascii=False, indent=2)
    return resumen


def main():
    ap = argparse.ArgumentParser(description="Convierte una canción JSON en MIDI y audio.")
    ap.add_argument("cancion")
    ap.add_argument("-o", "--salida", default="sonidos/musica")
    ap.add_argument("--modo", choices=["auto", "orquesta", "fluidsynth", "chip"], default="auto")
    ap.add_argument("--formatos", default="wav,mp3")
    ap.add_argument("--sf2", help="otro SoundFont (.sf2)")
    ap.add_argument("--lufs", type=float, help="sonoridad final (por defecto -14, la de las plataformas)")
    ap.add_argument("--solo-midi", action="store_true")
    ap.add_argument("--nombre", help="nombre de los archivos de salida (por defecto, el del JSON)")
    a = ap.parse_args()
    if a.nombre:
        cancion = leer_json(a.cancion)
        cancion["nombre"] = a.nombre
        tmp = Path(a.salida) / f".{a.nombre}.json"
        tmp.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(json.dumps(cancion, ensure_ascii=False), encoding="utf-8")
        a.cancion = str(tmp)
    formatos = [f.strip() for f in a.formatos.split(",") if f.strip()]
    print(f"Generando {a.cancion} en {a.salida}")
    try:
        generar(a.cancion, a.salida, a.modo, formatos, a.sf2, a.solo_midi, a.lufs)
    finally:
        if a.nombre:
            Path(a.cancion).unlink(missing_ok=True)


if __name__ == "__main__":
    main()
