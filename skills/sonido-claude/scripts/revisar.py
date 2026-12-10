"""Revisión de audio para Claude, que no oye: mide cada archivo y dibuja su espectrograma.

Uso:
  python3 revisar.py sonidos/efectos                 todos los audios de la carpeta
  python3 revisar.py salto.wav moneda.wav --tipo efecto
  python3 revisar.py sonidos/musica --tipo musica

Para cada archivo da: duración, pico, sonoridad (LUFS), silencio al principio y al final,
cortes bruscos, saturación, ataque y caída, reparto de energía (graves/medios/agudos),
brillo, y el contorno de tono (si sube, baja o salta). Guarda en <carpeta>/revision/:
  <nombre>.png   espectrograma (arriba, con ejes de tiempo y Hz) + forma de onda (abajo)
  hoja.png       todos los espectrogramas juntos, en el orden en que se listan
  informe.json   todas las medidas y avisos

Mira siempre las imágenes con la herramienta de leer archivos: son tus oídos.
"""
import argparse
import cmath
import json
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import correr, decodificar, duracion, ffmpeg, ffprobe  # noqa: E402

EXT = {".wav", ".mp3", ".ogg", ".opus", ".m4a", ".flac", ".aif", ".aiff"}
SR_ANALISIS = 22050
N_FFT = 2048
NOMBRES_NOTA = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


# ---------------------------------------------------------------- análisis propio (sin numpy)

def fft(x):
    n = len(x)
    j = 0
    a = list(x)
    for i in range(1, n):
        bit = n >> 1
        while j & bit:
            j ^= bit
            bit >>= 1
        j |= bit
        if i < j:
            a[i], a[j] = a[j], a[i]
    largo = 2
    while largo <= n:
        w = cmath.exp(-2j * math.pi / largo)
        mitad = largo // 2
        for i in range(0, n, largo):
            wk = 1
            for k in range(i, i + mitad):
                u, v = a[k], a[k + mitad] * wk
                a[k], a[k + mitad] = u + v, u - v
                wk *= w
        largo <<= 1
    return a


def nombre_nota(f):
    if f <= 0:
        return "-"
    m = 69 + 12 * math.log2(f / 440.0)
    r = int(round(m))
    return f"{NOMBRES_NOTA[r % 12]}{r // 12 - 1}"


def analizar(muestras, sr=SR_ANALISIS, max_tramas=90):
    n = len(muestras)
    res = {}
    if n == 0:
        return res
    N_FFT = 1024 if n < 1.5 * sr else 2048  # sonidos cortos: tramas más cortas para seguir el tono
    # envolvente en ventanas de 10 ms
    v = max(1, int(sr * 0.01))
    rms = [math.sqrt(sum(x * x for x in muestras[i:i + v]) / len(muestras[i:i + v]) or 0) for i in range(0, n, v)]
    pico_rms = max(rms) or 1e-9
    i_pico = rms.index(pico_rms)
    i_ataque = next(k for k, x in enumerate(rms) if x >= 0.7 * pico_rms)
    res["ataque_ms"] = round(i_ataque * 10, 1)
    caida = next((k for k in range(i_pico, len(rms)) if rms[k] < pico_rms * 0.1), None)
    res["caida_20db_ms"] = round((caida - i_pico) * 10, 1) if caida is not None else None

    # bordes: ¿empieza o termina con un salto brusco? (posible clic)
    borde = max(1, int(sr * 0.003))
    pico_abs = max(abs(x) for x in muestras) or 1e-9
    res["inicio_brusco"] = abs(muestras[0]) > 0.1 * pico_abs
    res["final_brusco"] = max(abs(x) for x in muestras[-borde:]) > 0.1 * pico_abs

    # espectro por tramas
    ventana = [0.5 - 0.5 * math.cos(2 * math.pi * i / (N_FFT - 1)) for i in range(N_FFT)]
    if n < N_FFT:
        posiciones = [0]
    else:
        salto = max(N_FFT // 8, (n - N_FFT) // max_tramas)
        posiciones = list(range(0, n - N_FFT + 1, salto))[:max_tramas]
    bandas = {"graves (<250 Hz)": 0.0, "medios (250-2k)": 0.0, "medios-agudos (2k-6k)": 0.0, "agudos (>6k)": 0.0}
    hz_bin = sr / N_FFT
    centroides, tonos, planitud = [], [], []
    for p in posiciones:
        trama = muestras[p:p + N_FFT]
        if len(trama) < N_FFT:
            trama = list(trama) + [0.0] * (N_FFT - len(trama))
        energia_t = sum(x * x for x in trama) / N_FFT
        if energia_t < (pico_rms * 0.03) ** 2:  # trama casi en silencio
            continue
        esp = fft([trama[i] * ventana[i] for i in range(N_FFT)])
        mag = [abs(esp[k]) ** 2 for k in range(1, N_FFT // 2)]
        total = sum(mag) or 1e-12
        cent = sum((k + 1) * hz_bin * m for k, m in enumerate(mag)) / total
        centroides.append(cent)
        for k, m in enumerate(mag):
            f = (k + 1) * hz_bin
            if f < 250:
                bandas["graves (<250 Hz)"] += m
            elif f < 2000:
                bandas["medios (250-2k)"] += m
            elif f < 6000:
                bandas["medios-agudos (2k-6k)"] += m
            else:
                bandas["agudos (>6k)"] += m
        geo = math.exp(sum(math.log(m + 1e-20) for m in mag) / len(mag))
        plano = geo / (total / len(mag))
        planitud.append(plano)
        # tono dominante (pico con interpolación parabólica), a partir de 40 Hz
        k0 = max(range(2, len(mag) - 1), key=lambda k: mag[k])
        a, b, c = math.log(mag[k0 - 1] + 1e-20), math.log(mag[k0] + 1e-20), math.log(mag[k0 + 1] + 1e-20)
        desv = 0.5 * (a - c) / (a - 2 * b + c) if (a - 2 * b + c) != 0 else 0.0
        f = (k0 + 1 + desv) * hz_bin
        if plano < 0.3 and f >= 40:
            tonos.append((p / sr, f))
    suma = sum(bandas.values()) or 1e-12
    res["energia_%"] = {k: round(100 * x / suma) for k, x in bandas.items()}
    if centroides:
        res["brillo_hz"] = round(sum(centroides) / len(centroides))
    if planitud:
        res["ruidoso_%"] = round(100 * sum(1 for x in planitud if x >= 0.3) / len(planitud))
    poco_fiable = res.get("ruidoso_%", 0) > 50
    if len(tonos) >= 2:
        fs = [f for _, f in tonos]
        ini = sorted(fs[:3])[len(fs[:3]) // 2]
        fin = sorted(fs[-3:])[len(fs[-3:]) // 2]
        saltos = sum(1 for a, b in zip(fs, fs[1:]) if abs(12 * math.log2(b / a)) > 1.5)
        razon = fin / ini
        tendencia = "sube" if razon > 1.12 else "baja" if razon < 0.89 else "estable"
        res["tono"] = {"inicio_hz": round(ini), "final_hz": round(fin), "min_hz": round(min(fs)),
                       "max_hz": round(max(fs)), "inicio_nota": nombre_nota(ini), "final_nota": nombre_nota(fin),
                       "tendencia": tendencia, "saltos": saltos}
        if poco_fiable or saltos > 12:
            res["tono"]["poco_fiable"] = "tono inestable o sonido de ruido: el contorno orienta poco"
    elif tonos:
        f = tonos[0][1]
        res["tono"] = {"inicio_hz": round(f), "inicio_nota": nombre_nota(f), "tendencia": "corto"}
    return res


# ---------------------------------------------------------------- medidas con ffmpeg

def medidas_ffmpeg(ruta):
    f = ffmpeg()
    m = {}
    _, out, _ = correr([ffprobe(), "-v", "error", "-select_streams", "a:0", "-show_entries",
                        "stream=sample_rate,channels,codec_name", "-of", "json", str(ruta)])
    try:
        s = json.loads(out)["streams"][0]
        m.update({"formato": s.get("codec_name"), "hz": int(s.get("sample_rate", 0)), "canales": s.get("channels")})
    except (ValueError, KeyError, IndexError):
        pass
    m["duracion_s"] = round(duracion(ruta), 3)
    _, _, err = correr([f, "-hide_banner", "-nostats", "-i", str(ruta), "-af",
                        "astats=measure_perchannel=none,ebur128=peak=true,silencedetect=n=-50dB:d=0.05",
                        "-f", "null", "-"])

    def num(patron):
        r = re.findall(patron, err)
        try:
            return float(r[-1]) if r else None
        except ValueError:
            return None

    m["pico_dbfs"] = _r(num(r"Peak level dB:\s*(-?[\d.]+|-inf)"))
    m["rms_dbfs"] = _r(num(r"RMS level dB:\s*(-?[\d.]+|-inf)"))
    m["dc"] = num(r"DC offset:\s*(-?[\d.]+)")
    m["muestras_al_tope"] = int(num(r"Peak count:\s*(\d+)") or 0) if num(r"Peak level dB:\s*(-?[\d.]+)") and num(r"Peak level dB:\s*(-?[\d.]+)") > -0.1 else 0
    resumen = err.split("Summary:")[-1] if "Summary:" in err else ""
    i = re.search(r"I:\s*(-?[\d.]+) LUFS", resumen)
    lra = re.search(r"LRA:\s*(-?[\d.]+) LU", resumen)
    tp = re.search(r"Peak:\s*(-?[\d.]+) dBFS", resumen)
    m["lufs"] = float(i.group(1)) if i else None
    m["lra_lu"] = float(lra.group(1)) if lra else None
    m["pico_real_dbtp"] = float(tp.group(1)) if tp else None
    if m["lufs"] is not None and m["lufs"] <= -69:
        m["lufs"] = None  # demasiado corto para medir sonoridad integrada
    starts = [float(x) for x in re.findall(r"silence_start:\s*(-?[\d.]+)", err)]
    ends = [float(x) for x in re.findall(r"silence_end:\s*(-?[\d.]+)", err)]
    m["silencio_inicio_s"] = round(ends[0], 3) if starts and abs(starts[0]) < 0.001 and ends else 0.0
    dur = m["duracion_s"]
    if starts and (len(ends) < len(starts) or (ends and ends[-1] >= dur - 0.01)):
        m["silencio_final_s"] = round(dur - starts[-1], 3)
    else:
        m["silencio_final_s"] = 0.0
    huecos = [(round(s, 2), round(e - s, 2)) for s, e in zip(starts, ends) if s > 0.001 and e < dur - 0.01 and e - s > 0.5]
    if huecos:
        m["huecos_de_silencio"] = huecos
    return m


def _r(x):
    return round(x, 2) if isinstance(x, float) else x


def avisos(m, tipo):
    av = []
    if m.get("pico_dbfs") is not None and m["pico_dbfs"] > -0.3:
        av.append(f"pico a {m['pico_dbfs']} dBFS: roza 0 dB y puede saturar")
    if m.get("muestras_al_tope", 0) > 2:
        av.append(f"{m['muestras_al_tope']} muestras al tope: está saturado (recortado)")
    if m.get("pico_real_dbtp") is not None and m["pico_real_dbtp"] > -1.0:
        av.append(f"pico real {m['pico_real_dbtp']} dBTP (más de -1): puede saturar al pasar a MP3 u OGG")
    if m.get("rms_dbfs") is not None and m["rms_dbfs"] < -32:
        av.append(f"muy flojo (RMS {m['rms_dbfs']} dBFS)")
    if m.get("dc") is not None and abs(m["dc"]) > 0.01:
        av.append(f"desplazamiento de continua {m['dc']}: centra la onda")
    if tipo == "efecto":
        if m.get("silencio_inicio_s", 0) > 0.02:
            av.append(f"empieza con {m['silencio_inicio_s']} s de silencio: sonará con retraso")
        if m.get("silencio_final_s", 0) > 0.3:
            av.append(f"acaba con {m['silencio_final_s']} s de silencio: recórtalo")
    else:
        if m.get("lufs") is not None and not -17 <= m["lufs"] <= -11:
            av.append(f"sonoridad {m['lufs']} LUFS, lejos de -14 (lo normal para música)")
        for ini, dur in m.get("huecos_de_silencio", []):
            av.append(f"silencio de {dur} s a los {ini} s: ¿falta una pista en esa sección?")
    if m.get("bucle"):
        if m.get("empalme_salto", 0) > 0.25:
            av.append(f"el bucle salta {m['empalme_salto']} al empalmar el final con el principio: se oirá un clic")
    else:
        if m.get("inicio_brusco"):
            av.append("empieza de golpe (sin ataque): puede oírse un clic al principio")
        if m.get("final_brusco"):
            av.append("termina de golpe: puede oírse un clic al final (añade relajación o fundido)")
    return av


# ---------------------------------------------------------------- imágenes

def imagenes(ruta, destino, tipo):
    f = ffmpeg()
    espec = destino.with_suffix(".espec.png")
    onda = destino.with_suffix(".onda.png")
    escala = "log" if tipo == "efecto" else "lin"
    stop = 16000 if tipo == "efecto" else 8000
    correr([f, "-hide_banner", "-v", "error", "-y", "-i", str(ruta), "-lavfi",
            f"aformat=channel_layouts=mono,showspectrumpic=s=900x380:legend=1:scale=log:fscale={escala}:"
            f"stop={stop}:drange=90:color=intensity", "-frames:v", "1", str(espec)])
    _, out, _ = correr([ffprobe(), "-v", "error", "-show_entries", "stream=width", "-of", "csv=p=0", str(espec)])
    try:
        ancho = int(out.decode().strip().splitlines()[0])
    except (ValueError, IndexError):
        ancho = 1100
    correr([f, "-hide_banner", "-v", "error", "-y", "-i", str(ruta), "-lavfi",
            f"aformat=channel_layouts=mono,showwavespic=s={ancho}x160:colors=#5ec8ff:scale=lin,"
            f"pad=iw:ih+8:0:4:color=#101018", "-frames:v", "1", str(onda)])
    correr([f, "-hide_banner", "-v", "error", "-y", "-i", str(espec), "-i", str(onda), "-filter_complex",
            "[0:v]format=rgb24[a];[1:v]format=rgb24[b];[a][b]vstack", "-frames:v", "1", str(destino)])
    for x in (espec, onda):
        x.unlink(missing_ok=True)
    return destino if destino.exists() else None


def hoja(pngs, destino, columnas=3):
    pngs = [p for p in pngs if p and p.exists()]
    if not pngs:
        return None
    f = ffmpeg()
    entradas = []
    for p in pngs:
        entradas += ["-i", str(p)]
    n = len(pngs)
    if n == 1:
        correr([f, "-v", "error", "-y", "-i", str(pngs[0]), str(destino)])
        return destino
    filas = math.ceil(n / columnas)
    # todas las imágenes miden lo mismo si son del mismo tipo; se escalan a 600 px de ancho por si acaso
    pre = ";".join(f"[{i}:v]scale=600:-2,format=rgb24[v{i}]" for i in range(n))
    total = filas * columnas
    relleno = ""
    if total > n:
        relleno = ";" + ";".join(f"color=c=#101018:s=600x10,format=rgb24[r{i}]" for i in range(n, total))
    # layout por posiciones: columnas de 600 px, filas del alto de la primera imagen
    disp = []
    for i in range(total):
        c, r = i % columnas, i // columnas
        y = "+".join(["h0"] * r) if r else "0"
        disp.append(f"{c * 600}_{y}")
    etiquetas = "".join(f"[v{i}]" if i < n else f"[r{i}]" for i in range(total))
    filtro = pre + relleno + f";{etiquetas}xstack=inputs={total}:layout={'|'.join(disp)}:fill=#101018"
    cod, _, err = correr([f, "-v", "error", "-y"] + entradas + ["-filter_complex", filtro, "-frames:v", "1", str(destino)])
    if cod != 0:
        print(f"  (no se pudo montar la hoja: {err.strip()[-200:]})")
        return None
    return destino


# ---------------------------------------------------------------- principal

def recoger(rutas):
    archivos = []
    for r in rutas:
        p = Path(r)
        if p.is_dir():
            todos = sorted(x for x in p.iterdir() if x.suffix.lower() in EXT)
            # si hay el mismo sonido en varios formatos, revisa solo uno (wav > ogg > mp3 > ...)
            por_nombre = {}
            orden = [".wav", ".flac", ".ogg", ".opus", ".m4a", ".mp3", ".aif", ".aiff"]
            for x in todos:
                ya = por_nombre.get(x.stem)
                if ya is None or orden.index(x.suffix.lower()) < orden.index(ya.suffix.lower()):
                    por_nombre[x.stem] = x
            archivos += sorted(por_nombre.values())
        elif p.suffix.lower() in EXT and p.exists():
            archivos.append(p)
        else:
            print(f"  ignoro {r}: no es un audio o no existe")
    return archivos


def main():
    ap = argparse.ArgumentParser(description="Mide audios y dibuja sus espectrogramas para revisarlos sin oírlos.")
    ap.add_argument("rutas", nargs="+")
    ap.add_argument("--tipo", choices=["auto", "efecto", "musica"], default="auto")
    ap.add_argument("-o", "--salida", help="carpeta de la revisión (por defecto <carpeta>/revision)")
    ap.add_argument("--sin-imagenes", action="store_true")
    a = ap.parse_args()

    archivos = recoger(a.rutas)
    if not archivos:
        sys.exit("No hay audios que revisar.")
    salida = Path(a.salida) if a.salida else archivos[0].parent / "revision"
    salida.mkdir(parents=True, exist_ok=True)
    ruta_informe = salida / "informe.json"
    informe = {}
    if ruta_informe.exists():
        try:
            informe = json.loads(ruta_informe.read_text(encoding="utf-8"))
        except ValueError:
            informe = {}

    pngs = []
    for ruta in archivos:
        m = medidas_ffmpeg(ruta)
        tipo = a.tipo if a.tipo != "auto" else ("efecto" if m.get("duracion_s", 0) < 6 else "musica")
        muestras = decodificar(ruta, 1, SR_ANALISIS)[0]
        m.update(analizar(muestras))
        m["tipo"] = tipo
        resumen = ruta.with_name(ruta.stem + ".resumen.json")
        if resumen.exists() and json.loads(resumen.read_text(encoding="utf-8")).get("bucle"):
            m["bucle"] = True
            # salto entre la última muestra y la primera, relativo al pico (0 = empalme perfecto)
            pico_abs = max(abs(x) for x in muestras) or 1.0
            m["empalme_salto"] = round(abs(muestras[-1] - muestras[0]) / pico_abs, 3)
        if tipo == "musica":
            for k in ("tono", "ataque_ms", "caida_20db_ms", "inicio_brusco"):
                m.pop(k, None)
        m["archivo"] = ruta.name
        m["avisos"] = avisos(m, tipo)
        if not a.sin_imagenes:
            png = imagenes(ruta, salida / f"{ruta.stem}.png", tipo)
            m["imagen"] = f"revision/{png.name}" if png else None
            pngs.append(png)
        informe[ruta.stem] = m

        t = m.get("tono", {}) if tipo == "efecto" else {}
        tono = ""
        if t.get("tendencia") in ("sube", "baja", "estable"):
            tono = f" · tono {t['inicio_nota']}→{t['final_nota']} ({t['tendencia']}"
            tono += (f", {t['saltos']} salto" + ("s" if t["saltos"] > 1 else "") + ")") if t.get("saltos") else ")"
            if t.get("poco_fiable"):
                tono += " [poco fiable]"
        sonoridad = (f"{m['lufs']} LUFS · " if m.get("lufs") is not None else "") + f"RMS {m.get('rms_dbfs')} dB"
        print(f"{ruta.name}: {m['duracion_s']} s · pico {m.get('pico_dbfs')} dBFS · {sonoridad} · "
              f"brillo {m.get('brillo_hz', '-')} Hz" + (f" · ataque {m.get('ataque_ms')} ms{tono}" if tipo == "efecto" else
              f" · rango dinámico {m.get('lra_lu')} LU"))
        print(f"   energía: " + ", ".join(f"{k} {v}%" for k, v in m.get("energia_%", {}).items()))
        for x in m["avisos"]:
            print(f"   ⚠ {x}")

    ruta_informe.write_text(json.dumps(informe, ensure_ascii=False, indent=2), encoding="utf-8")
    if pngs and not a.sin_imagenes:
        h = hoja(pngs, salida / "hoja.png", columnas=3 if len(pngs) > 4 else 2)
        if h:
            orden = ", ".join(p.stem for p in archivos)
            print(f"\nHoja de espectrogramas: {h}\n  orden (izquierda a derecha, de arriba abajo): {orden}")
    print(f"Informe: {ruta_informe}")
    print("Imágenes por sonido en", salida)


if __name__ == "__main__":
    main()
