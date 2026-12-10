"""Sampler orquestal del modo realista: canción JSON (la notación de siempre) -> WAV con instrumentos grabados.

Lo llama musica.py --modo orquesta con el Python del entorno realista (necesita numpy, scipy y soundfile):
  <venv>/bin/python realista/orquesta.py cancion.json salida.wav --cola 4
  <venv>/bin/python realista/orquesta.py --mapa violines        enseña el mapa de samples de un instrumento

Cada pista elige instrumento con "realista": "violines:spic" (instrumento:técnica). Si no lo pone, se traduce
su "instrumento" General MIDI (cuerdas -> violines, trompa -> trompas, ...). Las pistas con "bateria": true usan
la percusión del catálogo (bombo, platos, gong, tambor de marco...).

El sampler elige el sample más cercano en tono, la capa de dinámica según la fuerza de la nota y va rotando
las tomas (round robin); transpone remuestreando, aplica la articulación y una caída natural, panoramiza y
manda cada pista a una reverb de sala por convolución.
"""
import argparse
import json
import re
import sys
import zlib
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy import signal

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))
import midi  # noqa: E402
from comun import dir_cache  # noqa: E402

SR = 44100
CATALOGO = json.loads((AQUI / "catalogo.json").read_text(encoding="utf-8"))
NOMBRES = {"C": 0, "C#": 1, "DB": 1, "D": 2, "D#": 3, "EB": 3, "E": 4, "F": 5, "F#": 6, "GB": 6,
           "G": 7, "G#": 8, "AB": 8, "A": 9, "A#": 10, "BB": 10, "B": 11}
DINAMICAS = {"ppp": 1, "pp": 2, "p": 3, "mp": 4, "mf": 5, "f": 6, "ff": 7, "fff": 8}
GM_A_ORQUESTA = {
    "cuerdas": "violines", "cuerdas_lentas": "violines", "cuerdas_sinte": "violines", "violin": "violines",
    "violin_folk": "violines", "viola": "violas", "chelo": "chelos", "violonchelo": "chelos",
    "contrabajo": "contrabajo:pizz", "contrabajo_arco": "contrabajo", "pizzicato": "violines:pizz",
    "cuerdas_tremolo": "violines:trem", "arpa": "arpa", "timbales": "timbales", "trompeta": "trompeta",
    "trompeta_sordina": "trompeta", "trombon": "trombon", "tuba": "tuba", "trompa": "trompas",
    "metales": "trompas", "metales_sinte": "trompas", "flauta": "flauta", "flautin": "flauta", "oboe": "oboe",
    "clarinete": "oboe", "fagot": "oboe", "glockenspiel": "glockenspiel", "celesta": "glockenspiel",
    "campanilla": "glockenspiel", "campanas": "campanas_mano", "flauta_dulce": "flauta_dulce",
    "flauta_pan": "flauta_dulce", "ocarina": "ocarina", "guitarra_nylon": "laud", "guitarra_acero": "laud",
    "banjo": "laud", "sitar": "laud",
}


class ErrorOrquesta(Exception):
    pass


def dir_samples():
    return dir_cache() / "samples"


# ---------------------------------------------------------------- mapas de samples

def _nota_de(nombre):
    m = re.search(r"(?:^|_)([A-Ga-g])([#b]?)(-?\d)(?=_|$)", nombre)
    if not m:
        return None
    return 12 * (int(m.group(3)) + 1) + NOMBRES[(m.group(1) + m.group(2)).upper()]


def _capa_de(nombre):
    m = re.search(r"_(?:v|vl)(\d+)(?=_|$)", nombre, re.I)
    if m:
        return int(m.group(1))
    for tok in nombre.lower().split("_"):
        if tok in DINAMICAS:
            return DINAMICAS[tok]
    return 1


def _leer(ruta):
    x, sr = sf.read(str(ruta), dtype="float32", always_2d=True)
    if x.shape[1] == 1:
        x = np.repeat(x, 2, axis=1)
    x = x[:, :2]
    if sr != SR:
        x = signal.resample_poly(x, SR, sr, axis=0).astype("float32")
    return x


def _inicio(x):
    """Primer instante útil: quita el silencio inicial de la grabación."""
    env = np.abs(x).max(axis=1)
    pico = env.max() or 1.0
    idx = np.flatnonzero(env > pico * 0.02)
    return max(0, int(idx[0]) - int(0.004 * SR)) if len(idx) else 0


def _f0(x):
    """Frecuencia fundamental de una nota sostenida (YIN simplificado sobre 0,2 s del cuerpo)."""
    a = int(0.25 * SR)
    seg = x[a: a + 8192, 0].astype("float64")
    if len(seg) < 4096:
        return None
    seg -= seg.mean()
    ac = signal.fftconvolve(seg, seg[::-1])[len(seg) - 1:]
    d = 2 * (ac[0] - ac)
    cm = d[1:] * np.arange(1, len(d)) / np.maximum(np.cumsum(d[1:]), 1e-12)
    lo, hi = int(SR / 2500), int(SR / 35)
    for t in range(lo, hi):
        if cm[t] < 0.15 and cm[t] < cm[t + 1]:
            return SR / (t + 1)
    return None


def _tono_detectado(x):
    """Tono de una nota sin nombre (timbales): pico más fuerte entre 60 y 400 Hz."""
    seg = x[int(0.03 * SR): int(0.03 * SR) + 16384, 0]
    esp = np.abs(np.fft.rfft(seg * np.hanning(len(seg)), 65536))
    f = np.fft.rfftfreq(65536, 1 / SR)
    zona = (f > 60) & (f < 400)
    fr = f[zona][np.argmax(esp[zona])]
    return int(round(69 + 12 * np.log2(fr / 440)))


def _nivelar(lista, por_pico=False):
    """Cada librería graba a un nivel: lleva la capa más fuerte de cada instrumento a la misma referencia
    (RMS de -20 dBFS en el cuerpo de la nota, o pico de -6 dBFS en percusión), sin tocar la diferencia
    entre capas. Así "volumen" significa lo mismo en todos los instrumentos."""
    top = max(m["capa"] for m in lista)
    medidas = []
    for m in lista:
        if m["capa"] != top:
            continue
        x = _leer(dir_samples() / m["archivo"])[m["inicio"]:]
        cuerpo = x[int(0.03 * SR): int(1.0 * SR)] if not por_pico else x
        if len(cuerpo):
            medidas.append(float(np.abs(cuerpo).max()) if por_pico else float(np.sqrt((cuerpo ** 2).mean())))
    ref = float(np.median(medidas)) if medidas else 0.0
    g = (0.5 if por_pico else 0.1) / ref if ref > 1e-6 else 1.0
    for m in lista:
        m["ganancia"] = round(g, 4)


def construir_mapa(nombre, tecnica):
    """Lista de samples de un instrumento: [{archivo, nota, capa, inicio}], con la octava calibrada."""
    inst = CATALOGO["instrumentos"][nombre]
    carpeta = inst["tecnicas"].get(tecnica)
    if not carpeta:
        raise ErrorOrquesta(f"{nombre} no tiene la técnica '{tecnica}' (tiene: {', '.join(inst['tecnicas'])})")
    cache = dir_samples() / "mapas" / f"{nombre}_{tecnica}.json"
    if cache.exists():
        return json.loads(cache.read_text())
    raiz = dir_samples() / inst["lib"] / carpeta
    excluir = re.compile(inst["excluir"]) if inst.get("excluir") else None
    archivos = sorted(p for p in raiz.glob("*.flac") if not (excluir and excluir.search(p.name)))
    if not archivos:
        raise ErrorOrquesta(f"faltan los samples de {nombre}:{tecnica}. Ejecuta: python3 scripts/preparar.py --realista")
    mapa = []
    for p in archivos:
        x = _leer(p)
        nota = _tono_detectado(x) if inst.get("detectar_tono") else _nota_de(p.stem)
        if nota is None:
            continue
        mapa.append({"archivo": str(p.relative_to(dir_samples())), "nota": nota, "capa": _capa_de(p.stem),
                     "inicio": _inicio(x), "largo": len(x)})
    if not inst.get("detectar_tono"):
        # calibrar: cada librería nombra las notas a su manera (C3 o C4 = do central, y alguna va
        # desplazada). Se mide el tono real de varias notas y se aplica el desfase más repetido.
        votos = []
        for m in mapa[:: max(1, len(mapa) // 8)][:8]:
            f = _f0(_leer(dir_samples() / m["archivo"])[m["inicio"]:])
            if f:
                votos.append(int(round(69 + 12 * np.log2(f / 440))) - m["nota"])
        if votos:
            ajuste = max(set(votos), key=votos.count)
            if votos.count(ajuste) * 2 >= len(votos):
                for m in mapa:
                    m["nota"] += ajuste
    capas = sorted({m["capa"] for m in mapa})
    for m in mapa:
        m["capa"] = capas.index(m["capa"])
    _nivelar(mapa, por_pico=bool(inst.get("corta")))
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(mapa))
    return mapa


def mapa_percusion():
    """{nota GM: [samples]} con los archivos de percusión del catálogo."""
    cache = dir_samples() / "mapas" / "_percusion.json"
    if cache.exists():
        return {int(k): v for k, v in json.loads(cache.read_text()).items()}
    kit = {}
    for nota, d in CATALOGO["percusion"].items():
        rx = re.compile(d["archivos"] + r"\.flac$")
        raiz = dir_samples() / d["lib"]
        archivos = sorted(p for p in raiz.rglob("*.flac") if rx.match(str(p.relative_to(raiz))))
        lista = []
        for p in archivos:
            x = _leer(p)
            lista.append({"archivo": str(p.relative_to(dir_samples())), "capa": _capa_de(p.stem),
                          "inicio": _inicio(x), "largo": len(x)})
        capas = sorted({m["capa"] for m in lista})
        for m in lista:
            m["capa"] = capas.index(m["capa"])
        if lista:
            _nivelar(lista, por_pico=True)
            kit[int(nota)] = lista
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(kit))
    return kit


def resolver(pista):
    """(instrumento, técnica) de una pista."""
    txt = pista.get("realista")
    if not txt:
        gm = str(pista.get("instrumento", "")).lower()
        txt = GM_A_ORQUESTA.get(gm)
        if not txt:
            raise ErrorOrquesta(f"la pista '{pista.get('nombre')}' usa '{gm}', que no tiene versión grabada: "
                                f"ponle \"realista\": \"violines\" (u otro de: {', '.join(CATALOGO['instrumentos'])})")
    nombre, _, tecnica = txt.partition(":")
    nombre = CATALOGO["alias"].get(nombre, nombre)
    if ":" in nombre:
        nombre, _, tecnica = nombre.partition(":")
    if nombre not in CATALOGO["instrumentos"]:
        raise ErrorOrquesta(f"instrumento realista desconocido: {nombre}")
    return nombre, tecnica or "sus"


# ---------------------------------------------------------------- render

class Banco:
    def __init__(self):
        self.audio = {}
        self.rr = {}

    def sample(self, archivo):
        if archivo not in self.audio:
            self.audio[archivo] = _leer(dir_samples() / archivo)
        return self.audio[archivo]

    def elegir(self, lista, nota, fuerza, clave):
        """Sample más cercano en tono, capa según la fuerza y tomas alternas."""
        if nota is not None:
            dist = min(abs(m["nota"] - nota) for m in lista)
            cand = [m for m in lista if abs(m["nota"] - nota) == dist]
            # a igual distancia, mejor transponer hacia abajo (suena más natural)
            if len({m["nota"] for m in cand}) > 1:
                arriba = [m for m in cand if m["nota"] > nota]
                cand = arriba or cand
            raiz = cand[0]["nota"]
            cand = [m for m in cand if m["nota"] == raiz]
        else:
            cand = lista
        ncapas = max(m["capa"] for m in cand) + 1
        capa = min(ncapas - 1, int(fuerza / 128 * ncapas))
        en_capa = [m for m in cand if m["capa"] == capa] or cand
        k = self.rr.get((clave, capa), 0)
        self.rr[(clave, capa)] = k + 1
        return en_capa[k % len(en_capa)]


def transponer(x, semitonos):
    if abs(semitonos) < 1e-3:
        return x
    r = 2 ** (semitonos / 12)
    n = int(len(x) / r)
    pos = np.arange(n) * r
    return np.stack([np.interp(pos, np.arange(len(x)), x[:, c]) for c in range(2)], axis=1).astype("float32")


def respuesta_sala(segundos=2.4, semilla=7):
    """Respuesta al impulso de una sala: reflexiones tempranas + cola difusa que pierde agudos antes que graves."""
    rng = np.random.default_rng(semilla)
    n = int(segundos * SR)
    t = np.arange(n) / SR
    ir = np.zeros((n, 2), "float32")
    bandas = [((None, 600), segundos), ((600, 3500), segundos * 0.8), ((3500, None), segundos * 0.45)]
    for (lo, hi), rt in bandas:
        ruido = rng.standard_normal((n, 2))
        if lo and hi:
            sos = signal.butter(2, [lo, hi], "bandpass", fs=SR, output="sos")
        elif lo:
            sos = signal.butter(2, lo, "highpass", fs=SR, output="sos")
        else:
            sos = signal.butter(2, hi, "lowpass", fs=SR, output="sos")
        ir += (signal.sosfilt(sos, ruido, axis=0) * np.exp(-6.91 * t / rt)[:, None]).astype("float32")
    pre = int(0.018 * SR)
    ir = np.concatenate([np.zeros((pre, 2), "float32"), ir])[:n]
    ir[: int(0.01 * SR) + pre] *= np.linspace(0, 1, int(0.01 * SR) + pre)[:, None]
    for ms, g, lado in ((11, 0.5, 0), (17, 0.45, 1), (23, 0.35, 0), (31, 0.3, 1), (43, 0.22, 0), (52, 0.2, 1)):
        ir[int(ms / 1000 * SR), lado] += g
    return ir / np.sqrt((ir ** 2).sum(axis=0)).max()


def renderizar(cancion, ruta_wav, cola_s=4.0, sala=2.4, solo=None):
    c = midi.construir(cancion)
    seg_tick = 60.0 / c["tempo"] / midi.TPQ
    total = int((c["segundos"] + cola_s + sala) * SR)
    seco = np.zeros((total, 2), "float32")
    envio = np.zeros((total, 2), "float32")
    banco = Banco()
    kit = None
    rng = np.random.default_rng(zlib.crc32(str(cancion.get("titulo", "")).encode()))
    niveles = {}
    for i, (p, evs) in enumerate(zip(c["pistas"], c["eventos"])):
        if solo is not None and p.get("nombre") not in solo:
            continue
        pista = np.zeros((total, 2), "float32")
        bat = bool(p.get("bateria"))
        if bat:
            kit = kit or mapa_percusion()
            inst = {"relajacion": 3.0, "corta": True, "pan": 0.0}
        else:
            nombre, tecnica = resolver(p)
            inst = CATALOGO["instrumentos"][nombre]
            lista = construir_mapa(nombre, tecnica)
        art = float(p.get("articulacion", 0.92))
        rel = float(p.get("relajacion", inst.get("relajacion", 0.4)))
        corta = bat or inst.get("corta") or tecnica in ("spic", "stac", "pizz")
        for ini, d, n, v in evs:
            if bat:
                if n not in kit:
                    continue
                m = banco.elegir(kit[n], None, v, ("bat", n))
                semis = 0.0
            else:
                m = banco.elegir(lista, n, v, (i,))
                semis = n - m["nota"]
            x = transponer(banco.sample(m["archivo"])[m["inicio"]:], semis)
            dur_nota = d * seg_tick * (1.0 if corta else art)
            fin_nota = int(dur_nota * SR)
            largo = min(len(x), fin_nota + int(rel * SR * (2.5 if corta else 1.0)))
            x = x[:largo].copy()
            if not corta and largo > fin_nota:
                cola = largo - fin_nota
                x[fin_nota:] *= np.exp(-6.91 * np.arange(cola) / (rel * SR))[:, None]
            fundido = min(len(x), int(0.03 * SR))
            x[len(x) - fundido:] *= np.linspace(1, 0, fundido)[:, None]
            # la capa ya trae el timbre de la dinámica; la fuerza afina el volumen dentro de ella
            g = m.get("ganancia", 1.0) * (0.45 + 0.55 * v / 127) * (1 + rng.uniform(-0.03, 0.03))
            t0 = int(ini * seg_tick * SR)
            t1 = min(total, t0 + len(x))
            pista[t0:t1] += x[: t1 - t0] * g
        vol = (float(p.get("volumen", 100)) / 127) ** 1.6 * 10 ** (float(p.get("ganancia_db", 0)) / 20)
        pan = float(p.get("pan", inst.get("pan", 0.0)))
        ang = (pan + 1) * np.pi / 4
        pista[:, 0] *= vol * np.cos(ang) * 1.414
        pista[:, 1] *= vol * np.sin(ang) * 1.414
        niveles[p.get("nombre", str(i))] = float(np.sqrt((pista ** 2).mean()))
        seco += pista
        envio += pista * (float(p.get("reverb", 50)) / 127)
    envio = signal.sosfilt(signal.butter(2, 180, "highpass", fs=SR, output="sos"), envio, axis=0)
    humedo = signal.fftconvolve(envio, respuesta_sala(sala), axes=0)[:total].astype("float32")
    mezcla = seco + humedo * float(cancion.get("sala", 0.55))
    # quita graves inaudibles que solo comen margen
    mezcla = signal.sosfilt(signal.butter(2, 30, "highpass", fs=SR, output="sos"), mezcla, axis=0)
    fin = int((c["segundos"] + cola_s) * SR)
    mezcla = mezcla[:fin]
    pico = np.abs(mezcla).max() or 1.0
    sf.write(str(ruta_wav), (mezcla / pico * 0.89).astype("float32"), SR, subtype="PCM_16")
    c["niveles"] = niveles
    return c


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cancion", nargs="?")
    ap.add_argument("salida", nargs="?")
    ap.add_argument("--cola", type=float, default=4.0)
    ap.add_argument("--mapa", help="instrumento[:técnica] cuyo mapa de samples quieres ver")
    a = ap.parse_args()
    try:
        if a.mapa:
            nombre, _, tec = a.mapa.partition(":")
            for m in construir_mapa(nombre, tec or "sus"):
                print(f"  nota {m['nota']:3d}  capa {m['capa']}  {m['archivo']}")
            return
        cancion = json.loads(Path(a.cancion).read_text(encoding="utf-8"))
        renderizar(cancion, a.salida, a.cola)
        # procedencia de los samples, para la página de demo y los créditos
        capas, vistas = [], set()
        for p in cancion["pistas"]:
            if p.get("bateria"):
                libs = {d["lib"] for d in CATALOGO["percusion"].values()}
                desc = "percusión"
            else:
                nombre, tec = resolver(p)
                libs, desc = {CATALOGO["instrumentos"][nombre]["lib"]}, f"{nombre}:{tec}"
            for lib in sorted(libs):
                if (desc, lib) in vistas:
                    continue
                vistas.add((desc, lib))
                b = CATALOGO["bibliotecas"][lib]
                capas.append({"fuente": f"{p.get('nombre')} ({desc})", "biblioteca": b["nombre"],
                              "licencia": b["licencia"], "url": f"https://github.com/{b['repo']}"})
        Path(a.salida).with_suffix(".fuentes.json").write_text(
            json.dumps({"nombre": Path(a.salida).stem, "capas": capas}, ensure_ascii=False, indent=1), encoding="utf-8")
    except (ErrorOrquesta, midi.ErrorNotacion) as e:
        sys.exit(f"Error: {e}")


if __name__ == "__main__":
    main()
