"""Genera la demo completa de sonido-claude: efectos, música (FluidSynth y chip), revisión y página.

Uso:
  python3 ejemplos/crear_demo.py [carpeta]     (por defecto ./demo-sonido-claude)
"""
import subprocess
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
SCRIPTS = AQUI.parent / "scripts"
PY = sys.executable

EFECTOS = ["salto", "moneda", "golpe", "explosion", "clic", "subida_nivel",
           "laser", "dano", "powerup", "menu_aceptar", "error", "campana"]


def paso(*args):
    print("$", " ".join(str(a) for a in args))
    subprocess.run([PY, *map(str, args)], check=True)


def main():
    destino = Path(sys.argv[1] if len(sys.argv) > 1 else "demo-sonido-claude").resolve()
    efectos, musica = destino / "efectos", destino / "musica"
    paso(SCRIPTS / "preparar.py")
    paso(SCRIPTS / "efectos.py", "--preset", *EFECTOS, "-o", efectos, "--formatos", "wav,mp3,ogg")
    cancion = AQUI / "cancion-demo.json"
    paso(SCRIPTS / "musica.py", cancion, "-o", musica, "--formatos", "wav,mp3")
    paso(SCRIPTS / "musica.py", cancion, "-o", musica, "--modo", "chip", "--nombre", "cancion-demo-chip",
         "--formatos", "wav,mp3")
    paso(SCRIPTS / "revisar.py", efectos, "--tipo", "efecto")
    paso(SCRIPTS / "revisar.py", musica, "--tipo", "musica")
    paso(SCRIPTS / "demo.py", efectos, musica, "-o", destino / "index.html", "--titulo", "Demo de sonido-claude",
         "--subtitulo", "12 efectos hechos con código y una pieza de 30 s compuesta en MIDI: con FluidSynth "
                        "(GeneralUser GS) y en modo chip de 8 bits.")
    print(f"\nAbre {destino / 'index.html'}")


if __name__ == "__main__":
    main()
