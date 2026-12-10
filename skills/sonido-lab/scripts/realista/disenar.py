"""Diseño de efectos realistas por capas: grabaciones CC0 + IA local, recortadas, afinadas, filtradas y mezcladas.

Uso (con el Python del entorno realista):
  <venv>/bin/python realista/disenar.py receta.json [otra.json ...] -o sonidos/efectos --formatos wav,mp3,ogg
  <venv>/bin/python realista/disenar.py --buscar coin            busca en las bibliotecas descargadas

Receta:
{"nombre": "espada", "capas": [
   {"fuente": "kenney_rpg:drawKnife2", "db": 0},
   {"fuente": "kenney_impact:impactMetal_light_001", "inicio": 0.12, "tono": 5, "db": -6,
    "filtro": {"pasaaltos": 1500}, "fundido": [0, 0.3]},
   {"ia": "sword whoosh through the air", "segundos": 1.5, "semilla": 2, "db": -8}],
 "sala": {"segundos": 0.8, "mezcla": 0.15}, "pico_db": -1}

Capa: "fuente" (biblioteca:nombre del archivo, o ruta a un audio tuyo) o "ia" (descripción para Stable
Audio 3), "inicio" (s en la mezcla), "db", "tono" (semitonos, cambia también la duración), "recorte"
[desde, hasta] en s de la fuente, "fundido" [entrada, salida] en s, "filtro" {"pasaaltos", "pasabajos"},
"reverso", "pan" (-1 a 1), "repetir" {"veces", "cada", "tono_azar", "db_azar"} (pasos, monedas...).
Cada efecto deja <nombre>.fuentes.json con la procedencia y la licencia de cada capa.
"""
import argparse
import json
import random
import re
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy import signal

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))
sys.path.insert(0, str(AQUI))
from comun import convertir, leer_wav, limitar_pico_real  # noqa: E402
import ia  # noqa: E402
from orquesta import SR, _leer, dir_samples, respuesta_sala, transponer  # noqa: E402

FUENTES = json.loads((AQUI / "catalogo.json").read_text(encoding="utf-8"))["bibliotecas"]


def localizar(fuente):
    """'lib:nombre' -> (ruta, procedencia). También acepta una ruta a un archivo propio."""
    lib, sep, nombre = fuente.partition(":")
    if sep and lib in FUENTES:
        base = dir_samples() / lib
        cand = [p for p in base.rglob("*.flac") if p.stem == nombre or str(p.relative_to(base))[:-5] == nombre]
        if not cand:
            raise FileNotFoundError(f"no encuentro '{nombre}' en {lib} (prueba --buscar)")
        info = FUENTES[lib]
        return cand[0], {"fuente": f"{lib}:{cand[0].stem}", "biblioteca": info["nombre"],
                         "licencia": info["licencia"], "url": f"https://github.com/{info['repo']}"}
    p = Path(fuente).expanduser()
    if not p.exists():
        raise FileNotFoundError(f"no existe {fuente}")
    return p, {"fuente": p.name, "biblioteca": "archivo propio", "licencia": "la del archivo"}


def cargar_capa(capa):
    if "ia" in capa:
        ruta = ia.generar(capa["ia"], capa.get("segundos", 3.0), capa.get("semilla", 1), capa.get("cfg", 3.0),
                          capa.get("modelo", "efectos"), capa.get("negativo"))
        proc = {"fuente": f"IA: \"{capa['ia']}\" (semilla {capa.get('semilla', 1)})"} | ia.LICENCIA
    else:
        ruta, proc = localizar(capa["fuente"])
    x = _leer(ruta)
    if "recorte" in capa:
        a, b = capa["recorte"]
        x = x[int(a * SR): int(b * SR) if b else None]
    elif capa.get("auto_recorte", True):
        env = np.abs(x).max(axis=1)
        idx = np.flatnonzero(env > (env.max() or 1) * 0.01)
        if len(idx):
            x = x[max(0, idx[0] - int(0.002 * SR)): idx[-1] + 1]
    return x.copy(), proc


def procesar(x, capa, rng):
    if capa.get("reverso"):
        x = x[::-1].copy()
    tono = float(capa.get("tono", 0)) + rng.uniform(-1, 1) * float(capa.get("tono_azar", 0))
    x = transponer(x, tono)
    f = capa.get("filtro") or {}
    if f.get("pasaaltos"):
        x = signal.sosfilt(signal.butter(2, f["pasaaltos"], "highpass", fs=SR, output="sos"), x, axis=0)
    if f.get("pasabajos"):
        x = signal.sosfilt(signal.butter(2, f["pasabajos"], "lowpass", fs=SR, output="sos"), x, axis=0)
    fi, fo = capa.get("fundido", [0.002, 0.01])
    ni, no = min(len(x), int(fi * SR)), min(len(x), int(fo * SR))
    if ni:
        x[:ni] *= np.linspace(0, 1, ni)[:, None]
    if no:
        x[len(x) - no:] *= np.linspace(1, 0, no)[:, None] ** 2
    db = float(capa.get("db", 0)) + rng.uniform(-1, 1) * float(capa.get("db_azar", 0))
    x = x * 10 ** (db / 20)
    if "pan" in capa:
        ang = (float(capa["pan"]) + 1) * np.pi / 4
        x = x * np.array([np.cos(ang), np.sin(ang)]) * 1.414
    return x.astype("float32")


def disenar(receta, salida, formatos=("wav",)):
    nombre = receta["nombre"]
    rng = random.Random(receta.get("semilla", 1))
    piezas, procedencia = [], []
    for capa in receta["capas"]:
        x, proc = cargar_capa(capa)
        rep = capa.get("repetir") or {"veces": 1, "cada": 0}
        inicio = float(capa.get("inicio", 0))
        for k in range(int(rep.get("veces", 1))):
            c = dict(capa)
            c["tono_azar"] = rep.get("tono_azar", capa.get("tono_azar", 0))
            c["db_azar"] = rep.get("db_azar", capa.get("db_azar", 0))
            t = inicio + k * float(rep.get("cada", 0)) + rng.uniform(0, float(rep.get("tiempo_azar", 0)))
            piezas.append((t, procesar(x, c, rng)))
        procedencia.append(proc)
    total = max(int(t * SR) + len(x) for t, x in piezas)
    sala = receta.get("sala")
    cola = int(float(sala.get("segundos", 0.8)) * SR) if sala else 0
    mezcla = np.zeros((total + cola, 2), "float32")
    for t, x in piezas:
        i = int(t * SR)
        mezcla[i: i + len(x)] += x
    if sala:
        envio = signal.sosfilt(signal.butter(2, 250, "highpass", fs=SR, output="sos"), mezcla, axis=0)
        hum = signal.fftconvolve(envio, respuesta_sala(float(sala.get("segundos", 0.8))), axes=0)[: len(mezcla)]
        mezcla = mezcla + hum.astype("float32") * float(sala.get("mezcla", 0.15))
    mezcla = signal.sosfilt(signal.butter(2, float(receta.get("pasaaltos", 35)), "highpass", fs=SR, output="sos"),
                            mezcla, axis=0)
    # recorta el silencio de los extremos (mismo umbral que revisar.py: -50 dB) y funde el último tramo
    env = np.abs(mezcla).max(axis=1)
    pico = env.max() or 1.0
    vivo = np.flatnonzero(env > pico * 10 ** (-48 / 20))
    ini = max(0, (vivo[0] if len(vivo) else 0) - int(0.002 * SR))
    fin = min(len(mezcla), (vivo[-1] if len(vivo) else len(mezcla)) + int(0.01 * SR))
    mezcla = mezcla[ini:fin]
    nf = min(len(mezcla), int(float(receta.get("fundido_final", 0.05)) * SR))
    mezcla[len(mezcla) - nf:] *= np.linspace(1, 0, nf)[:, None] ** 2
    objetivo = 10 ** (float(receta.get("pico_db", -1.0)) / 20)
    mezcla = mezcla / (np.abs(mezcla).max() or 1.0) * objetivo
    salida = Path(salida)
    salida.mkdir(parents=True, exist_ok=True)
    ruta = salida / f"{nombre}.wav"
    sf.write(str(ruta), mezcla, SR, subtype="PCM_16")
    limitar_pico_real(ruta, leer_wav(ruta)[0], -1.0)
    extra = convertir(ruta, [f for f in formatos if f != "wav"])
    (salida / f"{nombre}.fuentes.json").write_text(json.dumps(
        {"nombre": nombre, "capas": procedencia}, ensure_ascii=False, indent=1), encoding="utf-8")
    (salida / "recetas").mkdir(exist_ok=True)
    (salida / "recetas" / f"{nombre}.json").write_text(json.dumps(receta, ensure_ascii=False, indent=1), encoding="utf-8")
    if "wav" not in formatos:
        ruta.unlink()
    print(f"  {nombre:<16} {len(mezcla) / SR:5.2f} s · {len(receta['capas'])} capas · "
          + ", ".join(sorted({p['fuente'].split(':')[0] if not p['fuente'].startswith('IA') else 'IA' for p in procedencia})))
    return [ruta] + extra


def buscar(texto):
    rx = re.compile(texto, re.I)
    for lib in FUENTES:
        base = dir_samples() / lib
        if base.exists():
            for p in sorted(base.rglob("*.flac")):
                if rx.search(str(p.relative_to(base))):
                    print(f"  {lib}:{p.stem}   ({sf.info(str(p)).duration:.2f} s)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("recetas", nargs="*")
    ap.add_argument("-o", "--salida", default="sonidos/efectos")
    ap.add_argument("--formatos", default="wav,mp3,ogg")
    ap.add_argument("--buscar", help="expresión a buscar en los nombres de las bibliotecas descargadas")
    a = ap.parse_args()
    if a.buscar:
        return buscar(a.buscar)
    formatos = [f.strip() for f in a.formatos.split(",") if f.strip()]
    for r in a.recetas:
        datos = json.loads(Path(r).read_text(encoding="utf-8"))
        for receta in datos if isinstance(datos, list) else [datos]:
            try:
                disenar(receta, a.salida, formatos)
            except (FileNotFoundError, RuntimeError) as e:
                sys.exit(f"Error en {receta.get('nombre')}: {e}")


if __name__ == "__main__":
    main()
