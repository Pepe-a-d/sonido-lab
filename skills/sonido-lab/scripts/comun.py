"""Utilidades comunes de sonido-lab: WAV, ffmpeg, rutas y conversión.

Solo biblioteca estándar de Python (3.8+), para que funcione igual en Mac, Linux y Windows.
"""
import json
import math
import os
import re
import shutil
import subprocess
import sys
import wave
from array import array
from pathlib import Path

SR = 44100
AQUI = Path(__file__).resolve().parent


# ---------------------------------------------------------------- rutas

def dir_cache():
    """Carpeta de la caché: SoundFont, samples, modelos de IA y el entorno del modo realista."""
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    else:
        base = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
    d = base / "sonido-lab"
    d.mkdir(parents=True, exist_ok=True)
    return d


def python_realista():
    """Python del entorno del modo realista (numpy, scipy, soundfile y MLX), o None si no está instalado."""
    v = dir_cache() / "venv"
    p = v / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    return p if p.exists() else None


def buscar(programa):
    """Como shutil.which, pero mira también las rutas típicas de Homebrew y Windows."""
    p = shutil.which(programa)
    if p:
        return p
    extras = ["/opt/homebrew/bin", "/usr/local/bin", "/usr/bin"]
    if os.name == "nt":
        pf = os.environ.get("ProgramFiles", r"C:\Program Files")
        extras += [rf"{pf}\FluidSynth\bin", rf"{pf}\fluidsynth\bin", rf"{pf}\ffmpeg\bin",
                   str(Path.home() / "scoop" / "shims"), r"C:\ProgramData\chocolatey\bin"]
    for carpeta in extras:
        for nombre in (programa, programa + ".exe"):
            c = Path(carpeta) / nombre
            if c.exists():
                return str(c)
    return None


def ffmpeg():
    p = buscar("ffmpeg")
    if not p:
        sys.exit("Falta ffmpeg. Ejecuta: python3 scripts/preparar.py")
    return p


def ffprobe():
    p = buscar("ffprobe")
    if not p:
        sys.exit("Falta ffprobe (viene con ffmpeg). Ejecuta: python3 scripts/preparar.py")
    return p


def correr(cmd, entrada=None):
    """Ejecuta un comando y devuelve (código, stdout, stderr) sin lanzar excepción."""
    r = subprocess.run(cmd, input=entrada, capture_output=True)
    return r.returncode, r.stdout, r.stderr.decode("utf-8", "replace")


# ---------------------------------------------------------------- WAV

def escribir_wav(ruta, canales, sr=SR):
    """Escribe una lista de canales (array('d') en [-1, 1]) como WAV de 16 bits."""
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    n = min(len(c) for c in canales)
    nc = len(canales)
    datos = array("h", bytes(2 * n * nc))
    for ci, c in enumerate(canales):
        for i in range(n):
            v = c[i]
            if v > 1.0:
                v = 1.0
            elif v < -1.0:
                v = -1.0
            datos[i * nc + ci] = int(round(v * 32767))
    if sys.byteorder == "big":
        datos.byteswap()
    with wave.open(str(ruta), "wb") as w:
        w.setnchannels(nc)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(datos.tobytes())
    return ruta


def leer_wav(ruta):
    """Lee un WAV de 16 bits y devuelve (canales, sr). Para otros formatos usa decodificar()."""
    with wave.open(str(ruta), "rb") as w:
        nc, ancho, sr, n = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
        crudo = w.readframes(n)
    if ancho != 2:
        return decodificar(ruta, canales=nc, sr=sr), sr
    datos = array("h")
    datos.frombytes(crudo)
    if sys.byteorder == "big":
        datos.byteswap()
    canales = [array("d", (x / 32768.0 for x in datos[ci::nc])) for ci in range(nc)]
    return canales, sr


def decodificar(ruta, canales=1, sr=SR):
    """Decodifica cualquier audio con ffmpeg. Devuelve una lista de canales array('d')."""
    cmd = [ffmpeg(), "-v", "error", "-i", str(ruta), "-f", "s16le", "-acodec", "pcm_s16le",
           "-ac", str(canales), "-ar", str(sr), "-"]
    cod, out, err = correr(cmd)
    if cod != 0:
        raise RuntimeError(f"ffmpeg no pudo leer {ruta}: {err.strip()[-300:]}")
    datos = array("h")
    datos.frombytes(out[: len(out) // 2 * 2])
    if sys.byteorder == "big":
        datos.byteswap()
    return [array("d", (x / 32768.0 for x in datos[ci::canales])) for ci in range(canales)]


def pico(canales):
    m = 0.0
    for c in canales:
        if len(c):
            m = max(m, max(c), -min(c))
    return m


def normalizar_pico(canales, objetivo_db=-1.0):
    """Escala para que el pico quede en objetivo_db dBFS."""
    p = pico(canales)
    if p <= 1e-9:
        return canales
    g = (10 ** (objetivo_db / 20.0)) / p
    return [array("d", (x * g for x in c)) for c in canales]


def db(x):
    return -120.0 if x <= 1e-6 else 20 * math.log10(x)


# ---------------------------------------------------------------- ffmpeg: volumen y formatos

def normalizar_lufs(entrada, salida, lufs=-14.0, tp=-1.0):
    """Normaliza la sonoridad con loudnorm en dos pasadas (lineal si se puede)."""
    f = ffmpeg()
    cod, _, err = correr([f, "-hide_banner", "-nostats", "-i", str(entrada), "-af",
                          f"loudnorm=I={lufs}:TP={tp}:LRA=11:print_format=json", "-f", "null", "-"])
    m = re.findall(r"\{[^{}]*\"input_i\"[^{}]*\}", err, re.S)
    if cod != 0 or not m:
        shutil.copyfile(entrada, salida)
        return None
    med = json.loads(m[-1])
    if med.get("input_i") in ("-inf", None):
        shutil.copyfile(entrada, salida)
        return med
    filtro = (f"loudnorm=I={lufs}:TP={tp}:LRA=11:measured_I={med['input_i']}:"
              f"measured_TP={med['input_tp']}:measured_LRA={med['input_lra']}:"
              f"measured_thresh={med['input_thresh']}:offset={med['target_offset']}:linear=true")
    tmp = Path(str(salida) + ".tmp.wav")
    cod, _, err = correr([f, "-hide_banner", "-v", "error", "-y", "-i", str(entrada), "-af", filtro,
                          "-ar", str(SR), "-c:a", "pcm_s16le", str(tmp)])
    if cod != 0:
        shutil.copyfile(entrada, salida)
        return med
    os.replace(tmp, salida)
    return med


def pico_real(ruta):
    """Pico real (entre muestras) en dBTP, medido por ffmpeg. None si no se puede medir."""
    cod, _, err = correr([ffmpeg(), "-hide_banner", "-nostats", "-i", str(ruta), "-af",
                          "ebur128=peak=true", "-f", "null", "-"])
    m = re.findall(r"Peak:\s*(-?[\d.]+|-inf) dBFS", err.split("Summary:")[-1])
    try:
        return float(m[-1]) if m else None
    except ValueError:
        return None


def limitar_pico_real(ruta, canales, maximo=-1.0, sr=SR):
    """Si el pico real pasa de `maximo` dBTP, baja el volumen y reescribe el WAV."""
    tp = pico_real(ruta)
    if tp is None or tp <= maximo:
        return canales
    g = 10 ** ((maximo - tp - 0.1) / 20.0)
    canales = [array("d", (x * g for x in c)) for c in canales]
    escribir_wav(ruta, canales, sr)
    return canales


def _encoder_disponible(nombre):
    _, out, _ = correr([ffmpeg(), "-hide_banner", "-encoders"])
    return re.search(rb"\s" + nombre.encode() + rb"\s", out) is not None


def convertir(wav, formatos):
    """Convierte un WAV a otros formatos (mp3, ogg, opus, m4a). Devuelve las rutas creadas."""
    wav = Path(wav)
    hechos = []
    for fmt in formatos:
        fmt = fmt.strip().lower().lstrip(".")
        if not fmt or fmt == "wav":
            continue
        destino = wav.with_suffix("." + fmt)
        if fmt == "mp3":
            codec = ["-c:a", "libmp3lame", "-q:a", "2"]
        elif fmt == "ogg":
            if _encoder_disponible("libvorbis"):
                codec = ["-c:a", "libvorbis", "-q:a", "5"]
            else:  # el Vorbis nativo de ffmpeg pide -strict -2 y solo admite 2 canales
                codec = ["-c:a", "vorbis", "-strict", "-2", "-ac", "2", "-q:a", "5"]
        elif fmt == "opus":
            codec = ["-c:a", "libopus", "-b:a", "128k"]
        elif fmt in ("m4a", "aac"):
            destino = wav.with_suffix(".m4a")
            codec = ["-c:a", "aac", "-b:a", "192k"]
        else:
            print(f"  formato desconocido: {fmt} (usa wav, mp3, ogg, opus o m4a)")
            continue
        cod, _, err = correr([ffmpeg(), "-hide_banner", "-v", "error", "-y", "-i", str(wav)] + codec + [str(destino)])
        if cod == 0:
            hechos.append(destino)
        else:
            print(f"  no se pudo crear {destino.name}: {err.strip()[-200:]}")
    return hechos


def duracion(ruta):
    cod, out, _ = correr([ffprobe(), "-v", "error", "-show_entries", "format=duration",
                          "-of", "default=nw=1:nk=1", str(ruta)])
    try:
        return float(out.decode().strip())
    except ValueError:
        return 0.0


def leer_json(ruta):
    with open(ruta, encoding="utf-8") as f:
        return json.load(f)
