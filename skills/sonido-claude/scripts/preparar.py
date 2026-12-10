"""Comprueba e instala lo que necesita sonido-claude: ffmpeg, FluidSynth y el SoundFont GeneralUser GS.

Uso:
  python3 preparar.py                 comprueba e instala lo que falte, sin preguntar
  python3 preparar.py --solo-comprobar

Imprime al final un JSON con el estado. Si FluidSynth no se puede instalar, la música
se genera igualmente en modo chip (8 bits), que no necesita nada.
"""
import argparse
import json
import os
import platform
import subprocess
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import buscar, dir_cache  # noqa: E402

SF2_URL = "https://github.com/mrbumpy409/GeneralUser-GS/raw/main/GeneralUser-GS.sf2"
SF2_NOMBRE = "GeneralUser-GS.sf2"
SF2_MIN_BYTES = 20_000_000

SISTEMA = platform.system()  # Darwin, Linux, Windows

PAQUETES = {
    "ffmpeg": {
        "Darwin": [["brew", "install", "ffmpeg"]],
        "Linux": [["sudo", "apt-get", "install", "-y", "ffmpeg"], ["sudo", "dnf", "install", "-y", "ffmpeg"]],
        "Windows": [["winget", "install", "-e", "--id", "Gyan.FFmpeg", "--accept-source-agreements",
                     "--accept-package-agreements"], ["choco", "install", "-y", "ffmpeg"],
                    ["scoop", "install", "ffmpeg"]],
    },
    "fluidsynth": {
        "Darwin": [["brew", "install", "fluid-synth"]],
        "Linux": [["sudo", "apt-get", "install", "-y", "fluidsynth"], ["sudo", "dnf", "install", "-y", "fluidsynth"]],
        "Windows": [["choco", "install", "-y", "fluidsynth"], ["scoop", "install", "fluidsynth"],
                    ["winget", "install", "-e", "--id", "FluidSynth.FluidSynth",
                     "--accept-source-agreements", "--accept-package-agreements"]],
    },
}


def instalar(programa):
    for cmd in PAQUETES[programa].get(SISTEMA, []):
        if not buscar(cmd[0]) and not (cmd[0] == "sudo" and buscar(cmd[2])):
            continue
        print(f"  instalando {programa}: {' '.join(cmd)}")
        env = dict(os.environ, HOMEBREW_NO_AUTO_UPDATE="1")
        try:
            subprocess.run(cmd, check=False, env=env, timeout=1800)
        except (OSError, subprocess.TimeoutExpired) as e:
            print(f"  falló: {e}")
        if buscar(programa):
            return True
    return bool(buscar(programa))


def descargar_sf2():
    destino = dir_cache() / SF2_NOMBRE
    if destino.is_file() and destino.stat().st_size > SF2_MIN_BYTES:
        return destino
    print(f"  descargando el SoundFont GeneralUser GS (~31 MB) en {destino}")
    tmp = destino.with_suffix(".part")
    try:
        with urllib.request.urlopen(SF2_URL, timeout=120) as r, open(tmp, "wb") as f:
            while True:
                bloque = r.read(1 << 20)
                if not bloque:
                    break
                f.write(bloque)
        with open(tmp, "rb") as f:
            cab = f.read(12)
        if cab[:4] != b"RIFF" or cab[8:12] != b"sfbk" or tmp.stat().st_size < SF2_MIN_BYTES:
            raise ValueError("el archivo descargado no es un SoundFont")
        os.replace(tmp, destino)
        return destino
    except Exception as e:  # noqa: BLE001
        print(f"  no se pudo descargar el SoundFont: {e}")
        tmp.unlink(missing_ok=True)
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--solo-comprobar", action="store_true")
    a = ap.parse_args()

    estado = {"sistema": SISTEMA, "python": platform.python_version()}
    for prog in ("ffmpeg", "fluidsynth"):
        ruta = buscar(prog)
        if not ruta and not a.solo_comprobar:
            instalar(prog)
            ruta = buscar(prog)
        estado[prog] = ruta
    sf2 = dir_cache() / SF2_NOMBRE
    if os.environ.get("SONIDO_SF2") and Path(os.environ["SONIDO_SF2"]).is_file():
        estado["soundfont"] = os.environ["SONIDO_SF2"]
    elif sf2.is_file() and sf2.stat().st_size > SF2_MIN_BYTES:
        estado["soundfont"] = str(sf2)
    elif not a.solo_comprobar:
        r = descargar_sf2()
        estado["soundfont"] = str(r) if r else None
    else:
        estado["soundfont"] = None

    estado["efectos"] = "listo" if estado["ffmpeg"] else "solo WAV (sin ffmpeg no hay MP3/OGG ni revisión)"
    estado["musica"] = "fluidsynth" if (estado["fluidsynth"] and estado["soundfont"]) else "chip (8 bits)"
    print(json.dumps(estado, ensure_ascii=False, indent=2))
    if not estado["ffmpeg"]:
        print("Falta ffmpeg: instálalo a mano (https://ffmpeg.org/download.html) y vuelve a ejecutar esto.")
        sys.exit(1)


if __name__ == "__main__":
    main()
