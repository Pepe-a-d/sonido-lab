"""Motor de efectos de sonido de sonido-claude.

Convierte recetas JSON (capas de osciladores con envolvente, deslizamiento de tono,
arpegio, vibrato, filtro, distorsión, eco...) en archivos WAV, y opcionalmente MP3/OGG.
Solo biblioteca estándar de Python.

Uso:
  python3 efectos.py --lista
  python3 efectos.py --preset moneda salto -o sonidos/efectos --formatos wav,mp3
  python3 efectos.py mis_recetas.json -o sonidos/efectos
  python3 efectos.py sonidos/efectos/recetas/salto.json -o sonidos/efectos   (tras retocarla)

La guía completa de parámetros está en references/efectos.md.
"""
import argparse
import copy
import json
import math
import random
import sys
import zlib
from array import array
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import (SR, AQUI, convertir, escribir_wav, leer_json, limitar_pico_real,  # noqa: E402
                   normalizar_pico)

TAU = 2 * math.pi
ARCHIVO_PRESETS = AQUI / "presets_efectos.json"

ALIAS_ONDA = {
    "sine": "seno", "sin": "seno", "square": "cuadrada", "pulse": "pulso", "saw": "sierra",
    "sawtooth": "sierra", "triangle": "triangulo", "triángulo": "triangulo", "tri": "triangulo",
    "noise": "ruido",
}
ALIAS_FILTRO = {
    "lowpass": "paso_bajo", "lp": "paso_bajo", "paso-bajo": "paso_bajo",
    "highpass": "paso_alto", "hp": "paso_alto", "paso-alto": "paso_alto",
    "bandpass": "paso_banda", "bp": "paso_banda", "paso-banda": "paso_banda",
}


# ---------------------------------------------------------------- piezas del sintetizador

def _blep(t, dt):
    """Corrección polyBLEP: quita el aliasing de los saltos de la cuadrada y la sierra."""
    if dt <= 0:
        return 0.0
    if t < dt:
        t /= dt
        return t + t - t * t - 1.0
    if t > 1.0 - dt:
        t = (t - 1.0) / dt
        return t * t + t + t + 1.0
    return 0.0


def envolvente(env, sr=SR):
    """ADSR con mantenido: a (ataque), d (caída), s (nivel sostenido), h (mantener), r (relajación)."""
    a = max(0.0, float(env.get("a", 0.005)))
    d = max(0.0, float(env.get("d", 0.05)))
    s = min(1.0, max(0.0, float(env.get("s", 0.7))))
    h = max(0.0, float(env.get("h", 0.0)))
    r = max(0.0, float(env.get("r", 0.1)))
    k = max(0.2, float(env.get("curva", 2.0)))
    na, nd, nh, nr = (int(round(x * sr)) for x in (a, d, h, r))
    out = array("d")
    out.extend(i / na for i in range(na))
    out.extend(s + (1.0 - s) * (1.0 - i / nd) ** k for i in range(nd))
    out.extend([s] * nh)
    out.extend(s * (1.0 - i / nr) ** k for i in range(nr))
    if not out:
        out.append(0.0)
    return out


def _coefs(tipo, fc, q, sr):
    fc = min(max(fc, 10.0), sr * 0.45)
    w = TAU * fc / sr
    cw, sw = math.cos(w), math.sin(w)
    alfa = sw / (2.0 * max(q, 0.05))
    if tipo == "paso_alto":
        b0, b1, b2 = (1 + cw) / 2, -(1 + cw), (1 + cw) / 2
    elif tipo == "paso_banda":
        b0, b1, b2 = alfa, 0.0, -alfa
    else:
        b0, b1, b2 = (1 - cw) / 2, 1 - cw, (1 - cw) / 2
    a0, a1, a2 = 1 + alfa, -2 * cw, 1 - alfa
    return b0 / a0, b1 / a0, b2 / a0, a1 / a0, a2 / a0


def _onda(c):
    o = str(c.get("onda", "cuadrada")).lower()
    return ALIAS_ONDA.get(o, o)


def render_capa(c, sr=SR, rng=None):
    """Sintetiza una capa y devuelve un array('d') mono sin normalizar."""
    rng = rng or random.Random(0)
    onda = _onda(c)
    if onda not in ("seno", "cuadrada", "pulso", "sierra", "triangulo", "ruido"):
        raise ValueError(f"onda desconocida: {onda} (usa seno, cuadrada, pulso, sierra, triangulo o ruido)")
    env = dict(c.get("env", {}))
    if "dur" in c:  # duración total fija: el mantenido rellena lo que falte
        fija = float(c["dur"])
        resto = sum(float(env.get(k, dflt)) for k, dflt in (("a", 0.005), ("d", 0.05), ("r", 0.1)))
        env["h"] = max(0.0, fija - resto)
    amp = envolvente(env, sr)
    n = len(amp)

    f0 = float(c.get("freq", sr if onda == "ruido" else 440.0))
    f1 = float(c.get("freq_fin", f0))
    desliz = float(c.get("desliz", n / sr))
    exp = str(c.get("curva", "exp")).lower() != "lineal" and f0 > 0 and f1 > 0
    saltos = sorted((float(t), float(f)) for t, f in c.get("saltos", []))
    arp = c.get("arpegio")
    arp_notas = [float(x) for x in arp.get("notas", [0])] if arp else None
    arp_paso = max(1e-4, float(arp.get("paso", 0.06))) if arp else 0
    arp_bucle = bool(arp.get("bucle", False)) if arp else False
    vib = c.get("vibrato")
    trem = c.get("tremolo")
    ciclo = float(c.get("ciclo", 0.5))
    ciclo_fin = float(c.get("ciclo_fin", ciclo))
    crudo = bool(c.get("crudo", False))
    vol = float(c.get("volumen", 1.0))
    dist = float(c.get("distorsion", 0.0))
    bits = c.get("bits")
    decimar = max(1, int(c.get("decimar", 1)))

    filtro = c.get("filtro")
    if filtro:
        ftipo = ALIAS_FILTRO.get(str(filtro.get("tipo", "paso_bajo")).lower(), str(filtro.get("tipo", "paso_bajo")).lower())
        fc0 = float(filtro.get("corte", 2000.0))
        fc1 = float(filtro.get("corte_fin", fc0))
        fq = float(filtro.get("q", 0.707))
        fdesliz = float(filtro.get("desliz", n / sr))
        b0, b1, b2, a1, a2 = _coefs(ftipo, fc0, fq, sr)
        x1 = x2 = y1 = y2 = 0.0

    if dist > 0:
        dg = 1.0 + dist * 9.0
        dnorm = math.tanh(dg)
    if bits:
        niveles = float(2 ** (int(bits) - 1))

    out = array("d", bytes(8 * n))
    fase = 0.0
    ruido = rng.uniform(-1, 1)
    retenido = 0.0
    salto_i = 0
    razon_salto = 1.0
    mult_activo = 1.0
    dio_vuelta = False
    sin, tanh = math.sin, math.tanh

    for i in range(n):
        t = i / sr
        # ---- frecuencia
        if f1 != f0 and desliz > 0:
            x = t / desliz
            if x > 1.0:
                x = 1.0
            f = f0 * (f1 / f0) ** x if exp else f0 + (f1 - f0) * x
        else:
            f = f0
        while salto_i < len(saltos) and t >= saltos[salto_i][0]:
            razon_salto = saltos[salto_i][1] / f0 if f0 else 1.0
            salto_i += 1
        mult = razon_salto
        if arp_notas:
            k = int(t / arp_paso)
            k = k % len(arp_notas) if arp_bucle else min(k, len(arp_notas) - 1)
            mult *= 2.0 ** (arp_notas[k] / 12.0)
        # los cambios de nota (saltos, arpegio) esperan al inicio del ciclo: así no hay clic
        if mult != mult_activo and (dio_vuelta or onda == "ruido" or i == 0):
            mult_activo = mult
        f *= mult_activo
        if vib:
            ret = float(vib.get("retardo", 0.0))
            if t >= ret:
                f *= 2.0 ** (float(vib.get("prof", 0.3)) * sin(TAU * float(vib.get("vel", 6.0)) * (t - ret)) / 12.0)

        # ---- oscilador
        dt = f / sr
        if onda == "ruido":
            fase += dt
            if fase >= 1.0:
                fase -= int(fase)
                ruido = rng.uniform(-1.0, 1.0)
            v = ruido
        else:
            fase += dt
            dio_vuelta = fase >= 1.0
            fase -= int(fase)
            if onda == "seno":
                v = sin(TAU * fase)
            elif onda == "triangulo":
                v = 4.0 * abs(fase - 0.5) - 1.0
            elif onda == "sierra":
                v = 2.0 * fase - 1.0
                if not crudo:
                    v -= _blep(fase, dt)
            else:
                pw = ciclo + (ciclo_fin - ciclo) * (i / n)
                v = 1.0 if fase < pw else -1.0
                if not crudo:
                    v += _blep(fase, dt) - _blep((fase - pw) % 1.0, dt)
                v -= 2.0 * pw - 1.0  # centra la onda: un pulso estrecho no lleva continua (golpe grave)

        # ---- filtro (coeficientes recalculados cada 16 muestras si el corte se mueve)
        if filtro:
            if fc1 != fc0 and i % 16 == 0:
                x = min(1.0, t / fdesliz) if fdesliz > 0 else 1.0
                fc = fc0 * (fc1 / fc0) ** x if fc0 > 0 and fc1 > 0 else fc0 + (fc1 - fc0) * x
                b0, b1, b2, a1, a2 = _coefs(ftipo, fc, fq, sr)
            y = b0 * v + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2
            x2, x1, y2, y1 = x1, v, y1, y
            v = y

        if dist > 0:
            v = tanh(v * dg) / dnorm
        if bits:
            v = round(v * niveles) / niveles
        if decimar > 1:
            if i % decimar == 0:
                retenido = v
            v = retenido
        if trem:
            v *= 1.0 - float(trem.get("prof", 0.5)) * (0.5 + 0.5 * sin(TAU * float(trem.get("vel", 8.0)) * t))
        out[i] = v * amp[i] * vol
    return out


def _mezclar_en(dest, fuente, desde, ganancia=1.0):
    fin = desde + len(fuente)
    if fin > len(dest):
        dest.extend([0.0] * (fin - len(dest)))
    for j, x in enumerate(fuente):
        dest[desde + j] += x * ganancia


def _eco(buf, eco, sr):
    retardo = max(0.005, float(eco.get("retardo", 0.15)))
    fb = min(0.95, max(0.0, float(eco.get("feedback", 0.35))))
    mezcla = float(eco.get("mezcla", 0.3))
    d = int(retardo * sr)
    repeticiones = 1 if fb <= 0 else min(40, int(math.log(0.001) / math.log(fb)) + 1)
    cola = min(int(3 * sr), d * repeticiones)
    buf = array("d", buf)
    buf.extend([0.0] * cola)
    humedo = array("d", bytes(8 * len(buf)))
    # paso bajo de un polo dentro del eco: cada repetición suena más apagada, como en una sala
    corte = float(eco.get("corte", 3500.0))
    k = 1.0 - math.exp(-TAU * min(corte, sr * 0.45) / sr)
    y = 0.0
    for i in range(d, len(buf)):
        y += k * ((buf[i - d] + fb * humedo[i - d]) - y)
        humedo[i] = y
    return array("d", (buf[i] + mezcla * humedo[i] for i in range(len(buf))))


def render_receta(receta, sr=SR, normalizar=True):
    """Mezcla todas las capas de una receta y devuelve un array('d') mono listo para guardar."""
    semilla = receta.get("semilla")
    if semilla is None:
        semilla = zlib.crc32(str(receta.get("nombre", "efecto")).encode())
    rng = random.Random(semilla)
    mezcla = array("d")
    capas = receta.get("capas") or []
    if not capas:
        raise ValueError(f"la receta '{receta.get('nombre')}' no tiene capas")
    for c in capas:
        sonido = render_capa(c, sr, rng)
        inicio = int(float(c.get("inicio", 0.0)) * sr)
        rep = c.get("repetir") or {}
        veces = max(1, int(rep.get("veces", 1)))
        cada = int(float(rep.get("cada", 0.1)) * sr)
        aten = float(rep.get("atenuar", 1.0))
        for k in range(veces):
            _mezclar_en(mezcla, sonido, inicio + k * cada, aten ** k)
    if receta.get("eco"):
        mezcla = _eco(mezcla, receta["eco"], sr)

    # bloqueo de continua (DC), recorte del silencio final y fundidos anticlic
    y = x1 = 0.0
    for i, x in enumerate(mezcla):
        y = x - x1 + 0.9975 * y
        x1 = x
        mezcla[i] = y
    p = max((abs(x) for x in mezcla), default=0.0)
    if p > 0:
        umbral = p * 0.001  # -60 dB respecto al pico
        fin = len(mezcla)
        while fin > 1 and abs(mezcla[fin - 1]) < umbral:
            fin -= 1
        fin = min(len(mezcla), fin + int(0.01 * sr))
        del mezcla[fin:]
    nf = min(len(mezcla), int(0.005 * sr))
    for j in range(nf):
        mezcla[len(mezcla) - 1 - j] *= j / nf
    ni = min(len(mezcla), int(0.001 * sr))
    for j in range(ni):
        mezcla[j] *= j / ni
    if normalizar:
        mezcla = normalizar_pico([mezcla], float(receta.get("pico_db", -1.0)))[0]
        v = float(receta.get("volumen", 1.0))
        if v != 1.0:
            mezcla = array("d", (x * v for x in mezcla))
    return mezcla


# ---------------------------------------------------------------- recetas, presets y transformaciones

def cargar_presets():
    datos = leer_json(ARCHIVO_PRESETS)
    return {p["nombre"]: p for p in datos["efectos"]}


def transformar(receta, tono=1.0, tiempo=1.0):
    """Multiplica todas las frecuencias por `tono` y todos los tiempos por `tiempo`."""
    r = copy.deepcopy(receta)
    for c in r.get("capas", []):
        if tono != 1.0:
            for k in ("freq", "freq_fin"):
                if k in c:
                    c[k] = float(c[k]) * tono
            if "saltos" in c:
                c["saltos"] = [[t, float(f) * tono] for t, f in c["saltos"]]
            if "filtro" in c:
                for k in ("corte", "corte_fin"):
                    if k in c["filtro"]:
                        c["filtro"][k] = float(c["filtro"][k]) * tono
        if tiempo != 1.0:
            env = c.setdefault("env", {})
            for k, dflt in (("a", 0.005), ("d", 0.05), ("h", 0.0), ("r", 0.1)):
                env[k] = float(env.get(k, dflt)) * tiempo
            for k in ("dur", "inicio", "desliz"):
                if k in c:
                    c[k] = float(c[k]) * tiempo
            if "saltos" in c:
                c["saltos"] = [[float(t) * tiempo, f] for t, f in c["saltos"]]
            if "arpegio" in c:
                c["arpegio"]["paso"] = float(c["arpegio"].get("paso", 0.06)) * tiempo
            if "repetir" in c:
                c["repetir"]["cada"] = float(c["repetir"].get("cada", 0.1)) * tiempo
            if "vibrato" in c and "retardo" in c["vibrato"]:
                c["vibrato"]["retardo"] = float(c["vibrato"]["retardo"]) * tiempo
            if "filtro" in c and "desliz" in c["filtro"]:
                c["filtro"]["desliz"] = float(c["filtro"]["desliz"]) * tiempo
    if tiempo != 1.0 and r.get("eco"):
        r["eco"]["retardo"] = float(r["eco"].get("retardo", 0.15)) * tiempo
    return r


def resolver(receta, presets):
    """Aplica `base` (un preset), `ajustes_capas`, `tono` y `escala_tiempo`."""
    receta = copy.deepcopy(receta)
    if "base" in receta:
        if receta["base"] not in presets:
            raise ValueError(f"preset desconocido: {receta['base']} (mira --lista)")
        base = copy.deepcopy(presets[receta["base"]])
        base.pop("descripcion", None)
        base.update({k: v for k, v in receta.items() if k != "base"})
        receta = base
    for i, ajuste in enumerate(receta.pop("ajustes_capas", []) or []):
        if i < len(receta.get("capas", [])) and ajuste:
            capa = receta["capas"][i]
            for k, v in ajuste.items():
                if k in ("env", "filtro", "vibrato", "tremolo", "arpegio", "repetir") and isinstance(v, dict):
                    capa[k] = {**capa.get(k, {}), **v}
                else:
                    capa[k] = v
    tono = float(receta.pop("tono", 1.0))
    tiempo = float(receta.pop("escala_tiempo", 1.0))
    if tono != 1.0 or tiempo != 1.0:
        receta = transformar(receta, tono, tiempo)
    return receta


def _redondear(x):
    if isinstance(x, float):
        return round(x, 5)
    if isinstance(x, list):
        return [_redondear(v) for v in x]
    if isinstance(x, dict):
        return {k: _redondear(v) for k, v in x.items()}
    return x


def _leer_recetas(ruta):
    datos = leer_json(ruta)
    if isinstance(datos, dict) and "efectos" in datos:
        datos = datos["efectos"]
    if isinstance(datos, dict):
        datos = [datos]
    for i, d in enumerate(datos):
        d.setdefault("nombre", f"{Path(ruta).stem}_{i + 1}" if len(datos) > 1 else Path(ruta).stem)
    return datos


def generar(recetas, salida, formatos=("wav",), presets=None):
    presets = presets or cargar_presets()
    salida = Path(salida)
    (salida / "recetas").mkdir(parents=True, exist_ok=True)
    hechos = []
    for r in recetas:
        r = resolver(r, presets)
        nombre = r["nombre"]
        with open(salida / "recetas" / f"{nombre}.json", "w", encoding="utf-8") as f:
            json.dump(_redondear(r), f, ensure_ascii=False, indent=2)
        variantes = max(1, int(r.get("variaciones", 1)))
        rango = float(r.get("variacion_tono", 0.06))
        rng = random.Random(zlib.crc32(nombre.encode()))
        for k in range(variantes):
            rv = r if k == 0 else transformar(r, tono=1.0 + rng.uniform(-rango, rango))
            if k > 0:
                rv["semilla"] = zlib.crc32(f"{nombre}{k}".encode())
            buf = render_receta(rv)
            archivo = salida / (f"{nombre}_{k + 1}.wav" if variantes > 1 else f"{nombre}.wav")
            escribir_wav(archivo, [buf])
            buf = limitar_pico_real(archivo, [buf], float(rv.get("pico_db", -1.0)))[0]
            extra = convertir(archivo, formatos)
            if "wav" not in formatos and extra:
                archivo.unlink()
                archivo = extra[0]
            hechos.append(archivo)
            print(f"  {archivo.name:<28} {len(buf) / SR:5.2f} s")
    return hechos


def main():
    ap = argparse.ArgumentParser(description="Genera efectos de sonido a partir de recetas JSON.")
    ap.add_argument("recetas", nargs="*", help="archivos JSON con una receta, una lista o {\"efectos\": [...]}")
    ap.add_argument("--preset", nargs="*", default=[], help="nombres de presets (mira --lista)")
    ap.add_argument("-o", "--salida", default="sonidos/efectos")
    ap.add_argument("--formatos", default="wav", help="lista separada por comas: wav,mp3,ogg,opus,m4a")
    ap.add_argument("--lista", action="store_true", help="muestra los presets disponibles")
    a = ap.parse_args()

    presets = cargar_presets()
    if a.lista:
        for p in presets.values():
            print(f"{p['nombre']:<20} {p.get('descripcion', '')}")
        return
    recetas = [{"base": n, "nombre": n} for n in a.preset]
    for ruta in a.recetas:
        recetas += _leer_recetas(ruta)
    if not recetas:
        ap.error("indica recetas JSON o --preset NOMBRE")
    formatos = [f.strip() for f in a.formatos.split(",") if f.strip()]
    print(f"Generando {len(recetas)} efecto(s) en {a.salida}")
    generar(recetas, a.salida, formatos, presets)
    print(f"Recetas resueltas en {Path(a.salida) / 'recetas'} (retócalas y vuelve a generarlas)")


if __name__ == "__main__":
    main()
