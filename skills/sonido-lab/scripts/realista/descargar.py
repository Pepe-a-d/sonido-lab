"""Descarga los samples del modo realista (solo lo que hace falta) y los guarda como FLAC de 16 bits.

Uso:
  python3 descargar.py                      todos los instrumentos, la percusión y las fuentes de efectos
  python3 descargar.py --instrumentos violines,chelos,trompas
  python3 descargar.py --lista              qué hay en el catálogo y cuánto ocupa cada cosa

Todo es CC0 (Versilian VSCO 2 CE y VCSL, Kenney). Se guarda en <caché>/samples/<biblioteca>/...
con un fuentes.json que dice de dónde salió cada archivo. Solo biblioteca estándar + ffmpeg.
"""
import argparse
import io
import json
import re
import subprocess
import sys
import urllib.parse
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))
from comun import buscar, dir_cache  # noqa: E402

CATALOGO = json.loads((AQUI / "catalogo.json").read_text(encoding="utf-8"))
AUDIO = re.compile(r"\.(wav|ogg|flac|aif|aiff)$", re.I)


def dir_samples():
    d = dir_cache() / "samples"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _get(url, intentos=3):
    ultimo = None
    for _ in range(intentos):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "sonido-lab"})
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            ultimo = e
    raise RuntimeError(f"no se pudo descargar {url}: {ultimo}")


def arbol(lib):
    """Lista de (ruta, tamaño) del repo de la biblioteca, guardada en caché."""
    info = CATALOGO["bibliotecas"][lib]
    cache = dir_cache() / "arboles" / f"{lib}.json"
    if cache.exists():
        return json.loads(cache.read_text())
    url = f"https://api.github.com/repos/{info['repo']}/git/trees/{info['rama']}?recursive=1"
    datos = json.loads(_get(url))
    lista = [(x["path"], x.get("size", 0)) for x in datos["tree"] if x["type"] == "blob"]
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(lista))
    return lista


def destino(lib, ruta):
    return dir_samples() / lib / Path(ruta).with_suffix(".flac")


def seleccionar(instrumentos=None, percusion=True, efectos=True):
    """Devuelve {lib: [(ruta, tamaño)]} con lo que hay que tener."""
    quiero = {}

    def poner(lib, filtro):
        for ruta, tam in arbol(lib):
            if AUDIO.search(ruta) and filtro(ruta):
                quiero.setdefault(lib, {})[ruta] = tam

    for nombre, inst in CATALOGO["instrumentos"].items():
        if instrumentos and nombre not in instrumentos:
            continue
        excluir = re.compile(inst["excluir"]) if inst.get("excluir") else None
        for carpeta in inst["tecnicas"].values():
            poner(inst["lib"], lambda r, c=carpeta, ex=excluir: r.startswith(c + "/") and not (ex and ex.search(r)))
    if percusion:
        for p in CATALOGO["percusion"].values():
            rx = re.compile(p["archivos"] + "$")
            poner(p["lib"], lambda r, rx=rx: bool(rx.match(r)))
    if efectos:
        for lib, patrones in CATALOGO["efectos"].items():
            if lib.startswith("_") or "zip" in CATALOGO["bibliotecas"][lib]:
                continue
            rxs = [re.compile(p + "$") for p in patrones]
            poner(lib, lambda r, rxs=rxs: any(rx.match(r) for rx in rxs))
    return {lib: sorted(d.items()) for lib, d in quiero.items()}


def a_flac(datos, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".tmp.flac")
    r = subprocess.run([buscar("ffmpeg"), "-v", "error", "-y", "-i", "pipe:0", "-c:a", "flac",
                        "-sample_fmt", "s16", str(tmp)], input=datos, capture_output=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.decode(errors="replace")[-200:])
    tmp.replace(dest)


def bajar_uno(lib, ruta):
    dest = destino(lib, ruta)
    if dest.exists():
        return 0
    info = CATALOGO["bibliotecas"][lib]
    url = f"https://raw.githubusercontent.com/{info['repo']}/{info['rama']}/{urllib.parse.quote(ruta)}"
    a_flac(_get(url), dest)
    return 1


def bajar_zip(lib):
    info = CATALOGO["bibliotecas"][lib]
    marca = dir_samples() / lib / ".hecho"
    if marca.exists():
        return 0
    url = f"https://raw.githubusercontent.com/{info['repo']}/{info['rama']}/{urllib.parse.quote(info['zip'])}"
    z = zipfile.ZipFile(io.BytesIO(_get(url)))
    n = 0
    for nombre in z.namelist():
        if AUDIO.search(nombre) and not nombre.startswith("__MACOSX"):
            a_flac(z.read(nombre), destino(lib, nombre))
            n += 1
    marca.write_text("ok")
    return n


def tam_carpeta(p):
    return sum(f.stat().st_size for f in Path(p).rglob("*") if f.is_file())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--instrumentos", help="lista separada por comas (por defecto, todos)")
    ap.add_argument("--sin-percusion", action="store_true")
    ap.add_argument("--sin-efectos", action="store_true")
    ap.add_argument("--lista", action="store_true")
    a = ap.parse_args()
    if not buscar("ffmpeg"):
        sys.exit("Falta ffmpeg: ejecuta preparar.py")
    instrumentos = set(a.instrumentos.split(",")) if a.instrumentos else None
    sel = seleccionar(instrumentos, not a.sin_percusion, not a.sin_efectos)

    if a.lista:
        for nombre, inst in CATALOGO["instrumentos"].items():
            tam = sum(t for r, t in arbol(inst["lib"]) if any(r.startswith(c + "/") for c in inst["tecnicas"].values()))
            print(f"{nombre:<14} {inst['lib']:<5} {', '.join(inst['tecnicas']):<22} {tam / 1e6:6.0f} MB en WAV")
        return

    total = sum(len(v) for v in sel.values())
    peso = sum(t for v in sel.values() for _, t in v)
    print(f"Samples: {total} archivos ({peso / 1e6:.0f} MB en WAV, ~{peso / 2.6e6:.0f} MB en FLAC)")
    hechos = 0
    with ThreadPoolExecutor(8) as ex:
        futuros = [ex.submit(bajar_uno, lib, ruta) for lib, v in sel.items() for ruta, _ in v]
        for i, f in enumerate(futuros, 1):
            try:
                hechos += f.result()
            except Exception as e:  # noqa: BLE001
                print(f"  ⚠ {e}")
            if i % 100 == 0:
                print(f"  {i}/{total}")
    if not a.sin_efectos:
        for lib, info in CATALOGO["bibliotecas"].items():
            if "zip" in info:
                hechos += bajar_zip(lib)
    fuentes = {lib: {k: info[k] for k in ("nombre", "repo", "licencia")} | {"url": f"https://github.com/{info['repo']}"}
               for lib, info in CATALOGO["bibliotecas"].items() if (dir_samples() / lib).exists()}
    (dir_samples() / "fuentes.json").write_text(json.dumps(fuentes, ensure_ascii=False, indent=2))
    print(f"Nuevos: {hechos} · ocupa {tam_carpeta(dir_samples()) / 1e6:.0f} MB en {dir_samples()}")


if __name__ == "__main__":
    main()
