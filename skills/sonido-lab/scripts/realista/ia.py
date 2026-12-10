"""IA local del modo realista: detecta el equipo, elige el modelo que cabe, lo instala y genera audio.

Usa Stable Audio 3 (Stability AI) con sus runtimes oficiales optimizados, que leen los pesos de
stabilityai/stable-audio-3-optimized en Hugging Face: ese repo no pide cuenta ni token.

Uso:
  python3 ia.py detectar                    qué equipo es y qué nivel le toca (no instala nada)
  python3 ia.py detectar --simular "sistema=Windows ram=32 gpu=nvidia vram=12 cc=8.9 nucleos=16"
  python3 ia.py instalar [--nivel medio] [--motor tflite]     (lo hace preparar.py --realista)
  python3 ia.py "Magic spell cast, shimmering sparkles" --segundos 3 --semillas 1-4 -o candidatos/
  python3 ia.py "Sword striking a metal shield, metallic clang" --segundos 8 --pulir --primer-golpe -o sonidos/
  python3 ia.py "Calm celtic harp and flute, fantasy village" --modelo musica --segundos 30 --pulir

Generar escribe un WAV por semilla para elegir el mejor con revisar.py. Cada generación se guarda en la
caché (misma descripción + semilla = mismo audio). disenar.py lo usa para las capas "ia".
--pulir recorta silencios y normaliza (efectos a -1 dBFS de pico, música a -14 LUFS).
Ojo: sm-sfx con 1-3 s a menudo da un retumbe grave sin agudos; pide 6-10 s y usa --primer-golpe.

Niveles (tabla completa en references/realista-ia.md):
  ninguno  sin IA: el modo realista usa solo las bibliotecas CC0 (descargar.py)
  pequeño  sm-sfx para efectos + sm-music para música (433 M parámetros cada uno)
  medio    sm-sfx para efectos + medium (1.4 B) para música

Licencia de los modelos: Stability AI Community License (gratis por debajo de 1 M$ de ingresos al año).
Solo biblioteca estándar; lo pesado corre dentro del entorno del runtime.
"""
import argparse
import ctypes
import hashlib
import json
import math
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import urllib.request
from array import array
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))
from comun import (buscar, dir_cache, escribir_wav, leer_wav, limitar_pico_real,  # noqa: E402
                   normalizar_lufs, normalizar_pico)

REPO_PESOS = "stabilityai/stable-audio-3-optimized"
TARBALL = "https://github.com/Stability-AI/stable-audio-3/archive/refs/heads/main.tar.gz"
PY_MIN, PY_MAX = (3, 10), (3, 13)  # lo que aceptan los runtimes (ai-edge-litert no pasa de 3.13)
LICENCIA = {"nombre": "Stable Audio 3 (Stability AI), generado en local",
            "licencia": "Stability AI Community License", "url": "https://stability.ai/license"}

# Umbrales: la tabla de references/realista-ia.md los explica.
RAM_MIN_IA = 6          # GB de RAM por debajo de los cuales no se instala IA
RAM_MEDIO = 16          # GB de RAM (o memoria unificada) para el modelo medium
NUCLEOS_MEDIO_CPU = 8   # en CPU, medium con menos núcleos tarda demasiado
VRAM_PEQUENO = 4        # GB de VRAM para los modelos small en TensorRT (pico ~1.9 GB)
VRAM_MEDIO = 8          # GB de VRAM para medium en TensorRT (pico ~6.5 GB a 2 min)
MARGEN_DISCO = 1.5      # GB libres que deben quedar después de instalar

# GB en disco de cada pieza por motor (tamaños del repo de pesos; "entorno" = paquetes de Python).
PESOS = {
    "mlx": {"t5": 0.57, "sm-sfx": 0.92, "sm-music": 0.92, "medium": 2.91, "same-s": 0.22, "same-l": 1.70,
            "entorno": 0.5},
    "tflite": {"t5": 0.56, "sm-sfx": 0.54, "sm-music": 0.54, "medium": 1.67, "same-s": 0.09, "same-l": 0.52,
               "entorno": 0.4},
    "tensorrt": {"t5": 0.62, "sm-sfx": 0.94, "sm-music": 0.94, "medium": 2.92, "same-s": 0.12, "same-l": 1.21,
                 "entorno": 4.0},
}
# MLX y TensorRT emparejan medium con SAME-L; TFLite lo decodifica con SAME-S (su opción por defecto).
DECODER = {"mlx": {"medium": "same-l"}, "tensorrt": {"medium": "same-l"}, "tflite": {}}
SCRIPT = {"mlx": "sa3_mlx.py", "tflite": "sa3_tflite.py", "tensorrt": "sa3_trt.py"}


def gb(n):
    return round(n / 1e9, 1)


# ------------------------------------------------------------------ detección

def _ram_bytes():
    s = platform.system()
    try:
        if s == "Darwin":
            return int(subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True).stdout)
        if s == "Linux":
            for linea in open("/proc/meminfo"):
                if linea.startswith("MemTotal:"):
                    return int(linea.split()[1]) * 1024
        if s == "Windows":
            class Estado(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
            e = Estado()
            e.dwLength = ctypes.sizeof(Estado)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(e))
            return int(e.ullTotalPhys)
    except Exception:  # noqa: BLE001
        pass
    return 0


def _gpus_nvidia():
    smi = buscar("nvidia-smi")
    if not smi:
        return []
    r = subprocess.run([smi, "--query-gpu=name,memory.total,compute_cap", "--format=csv,noheader,nounits"],
                       capture_output=True, text=True)
    gpus = []
    for linea in r.stdout.strip().splitlines():
        partes = [p.strip() for p in linea.split(",")]
        if len(partes) >= 3:
            try:
                gpus.append({"tipo": "nvidia", "nombre": partes[0], "vram_gb": round(float(partes[1]) / 1024, 1),
                             "cc": partes[2]})
            except ValueError:
                pass
    return gpus


def _arquitectura():
    m = platform.machine().lower()
    if m in ("amd64", "x86_64", "x64"):
        return "x86_64"
    if m in ("arm64", "aarch64"):
        return "arm64"
    return m


def detectar():
    sistema = platform.system()
    arq = _arquitectura()
    hw = {
        "sistema": sistema,
        "arquitectura": arq,
        "wsl": sistema == "Linux" and "microsoft" in platform.release().lower(),
        "ram_gb": gb(_ram_bytes()),
        "nucleos": os.cpu_count() or 1,
        "disco_libre_gb": gb(shutil.disk_usage(dir_cache()).free),
        "gpu": None,
    }
    if sistema == "Darwin" and arq == "arm64":
        chip = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True).stdout
        hw["gpu"] = {"tipo": "apple", "nombre": chip.strip() or "Apple Silicon", "vram_gb": hw["ram_gb"],
                     "nota": "memoria unificada: la GPU usa la RAM"}
    else:
        gpus = _gpus_nvidia()
        if gpus:
            hw["gpu"] = max(gpus, key=lambda g: g["vram_gb"])
    return hw


def simular(texto):
    """Convierte 'sistema=Windows ram=32 gpu=nvidia vram=12 cc=8.9 nucleos=16 disco=200' en un equipo."""
    v = dict(p.split("=", 1) for p in texto.split() if "=" in p)
    sistema = v.get("sistema", "Windows")
    hw = {"sistema": sistema, "arquitectura": v.get("arq", "arm64" if sistema == "Darwin" else "x86_64"),
          "wsl": v.get("wsl", "no") in ("si", "sí", "1", "true"),
          "ram_gb": float(v.get("ram", 16)), "nucleos": int(v.get("nucleos", 8)),
          "disco_libre_gb": float(v.get("disco", 100)), "gpu": None, "simulado": True}
    g = v.get("gpu", "")
    if g == "nvidia":
        hw["gpu"] = {"tipo": "nvidia", "nombre": v.get("nombre", "NVIDIA (simulada)"),
                     "vram_gb": float(v.get("vram", 8)), "cc": v.get("cc", "8.9")}
    elif g == "apple" or (sistema == "Darwin" and hw["arquitectura"] == "arm64"):
        hw["gpu"] = {"tipo": "apple", "nombre": "Apple Silicon (simulado)", "vram_gb": hw["ram_gb"]}
    return hw


# ------------------------------------------------------------------ elección

def _motores_trt_publicados():
    """Arquitecturas (sm_XX) con motores TensorRT ya compilados en el repo de pesos."""
    url = f"https://huggingface.co/api/models/{REPO_PESOS}/tree/main/tensorRT"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "sonido-lab"}),
                                    timeout=20) as r:
            return sorted({d["path"].rsplit("/", 1)[-1] for d in json.loads(r.read())
                           if d.get("type") == "directory" and d["path"].rsplit("/", 1)[-1].startswith("sm_")})
    except Exception:  # noqa: BLE001
        return []


def tamano(motor, nivel):
    p = PESOS[motor]
    if nivel == "pequeño":
        modelos = ["sm-sfx", "sm-music"]
    elif nivel == "medio":
        modelos = ["sm-sfx", "medium"]
    else:
        return 0.0
    decs = {DECODER[motor].get(m, "same-s") for m in modelos}
    return round(p["t5"] + p["entorno"] + sum(p[m] for m in modelos) + sum(p[d] for d in decs), 1)


def elegir(hw, motor=None, nivel=None, trt_publicados=None):
    """Devuelve el plan: motor, nivel, modelo de efectos y de música, tamaño y motivos."""
    motivos = []
    gpu = hw.get("gpu") or {}
    sistema, arq = hw["sistema"], hw["arquitectura"]

    if motor is None:
        if sistema == "Darwin" and arq == "arm64":
            motor = "mlx"
            motivos.append("Mac con Apple Silicon: runtime MLX en la GPU (memoria unificada)")
        elif sistema == "Linux" and gpu.get("tipo") == "nvidia":
            sm = "sm_" + gpu.get("cc", "").replace(".", "")
            publicados = trt_publicados if trt_publicados is not None else _motores_trt_publicados()
            if sm in publicados and gpu["vram_gb"] >= VRAM_PEQUENO:
                motor = "tensorrt"
                motivos.append(f"Linux{' (WSL2)' if hw.get('wsl') else ''} con {gpu['nombre']} ({sm}): "
                               f"hay motores TensorRT compilados para esa GPU")
            else:
                motor = "tflite"
                motivos.append(f"{gpu['nombre']} ({sm}) no tiene motores TensorRT ya compilados "
                               f"(hay: {', '.join(publicados) or 'ninguno'}); compilarlos lleva ~30 min, "
                               f"así que se usa la CPU (TFLite)")
        elif sistema == "Windows" and arq != "x86_64":
            return {"motor": None, "nivel": "ninguno", "motivos": [
                "Windows ARM: el runtime de CPU solo tiene paquetes para Windows x64"], "hw": hw}
        else:
            motor = "tflite"
            if gpu.get("tipo") == "nvidia":
                motivos.append(f"{gpu['nombre']} en {sistema}: el único runtime de NVIDIA que no pide cuenta "
                               f"(TensorRT) es para Linux, así que se usa la CPU con TFLite. En WSL2 se usaría la GPU "
                               f"si hay motores compilados para ella (hoy: sm_90 y sm_120, es decir H100/H200 y RTX 50)")
            else:
                motivos.append(f"{sistema} {arq} sin GPU compatible: runtime de CPU (TFLite/XNNPACK)")

    ram, nucleos, disco = hw["ram_gb"], hw["nucleos"], hw["disco_libre_gb"]
    if nivel is None:
        if ram < RAM_MIN_IA:
            nivel = "ninguno"
            motivos.append(f"solo {ram} GB de RAM (< {RAM_MIN_IA}): no cabe ningún modelo con holgura")
        elif motor == "tensorrt":
            v = gpu["vram_gb"]
            nivel = "medio" if v >= VRAM_MEDIO else "pequeño"
            motivos.append(f"{v} GB de VRAM: {'≥' if nivel == 'medio' else '<'} {VRAM_MEDIO} GB para medium")
        elif ram >= RAM_MEDIO and (motor == "mlx" or nucleos >= NUCLEOS_MEDIO_CPU):
            nivel = "medio"
            motivos.append(f"{ram} GB de RAM" + ("" if motor == "mlx" else f" y {nucleos} núcleos")
                           + ": cabe medium (1.4 B) para la música")
        else:
            nivel = "pequeño"
            if ram < RAM_MEDIO:
                motivos.append(f"{ram} GB de RAM (< {RAM_MEDIO} para medium): modelos small")
            else:
                motivos.append(f"{nucleos} núcleos (< {NUCLEOS_MEDIO_CPU}): medium en CPU sería muy lento")
    else:
        motivos.append(f"nivel elegido a mano: {nivel}")

    while nivel != "ninguno" and tamano(motor, nivel) + MARGEN_DISCO > disco:
        motivos.append(f"{tamano(motor, nivel)} GB para '{nivel}' no caben en {disco} GB libres "
                       f"(dejando {MARGEN_DISCO} GB)")
        nivel = "pequeño" if nivel == "medio" else "ninguno"

    if nivel == "ninguno":
        motivos.append("el modo realista seguirá funcionando con las bibliotecas CC0 (descargar.py)")
        return {"motor": None, "nivel": "ninguno", "motivos": motivos, "hw": hw}
    musica = "medium" if nivel == "medio" else "sm-music"
    return {
        "motor": motor, "nivel": nivel,
        "efectos": {"dit": "sm-sfx", "decoder": DECODER[motor].get("sm-sfx", "same-s")},
        "musica": {"dit": musica, "decoder": DECODER[motor].get(musica, "same-s")},
        "ocupa_gb": tamano(motor, nivel), "motivos": motivos, "hw": hw,
    }


# ------------------------------------------------------------------ instalación

def dir_runtime(motor):
    return dir_cache() / "sa3" / motor


def python_entorno():
    d = dir_cache() / "venv"
    return d / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def _version(py):
    r = subprocess.run([str(py), "-c", "import sys;print(sys.version_info[0],sys.version_info[1])"],
                       capture_output=True, text=True)
    try:
        return tuple(int(x) for x in r.stdout.split())
    except ValueError:
        return None


def _python_valido():
    """Un Python entre 3.10 y 3.13 para crear el entorno (lo instala si no hay)."""
    for c in [sys.executable] + [buscar(f"python3.{m}") for m in (12, 13, 11, 10)]:
        if c and (v := _version(c)) and PY_MIN <= v <= PY_MAX:
            return c
    if os.name == "nt" and buscar("py"):
        for m in (12, 13, 11, 10):
            r = subprocess.run(["py", f"-3.{m}", "-c", "import sys;print(sys.executable)"],
                               capture_output=True, text=True)
            if r.returncode == 0:
                return r.stdout.strip()
    print("  no hay un Python 3.10-3.13; instalando Python 3.12")
    if platform.system() == "Darwin" and buscar("brew"):
        subprocess.run(["brew", "install", "python@3.12"], env=dict(os.environ, HOMEBREW_NO_AUTO_UPDATE="1"))
    elif os.name == "nt" and buscar("winget"):
        subprocess.run(["winget", "install", "-e", "--id", "Python.Python.3.12",
                        "--accept-source-agreements", "--accept-package-agreements"])
    c = buscar("python3.12")
    if c:
        return c
    raise SystemExit("No hay un Python 3.10-3.13 y no se pudo instalar: instala Python 3.12 y repite.")


def _bajar_runtime(motor):
    """Baja solo la carpeta optimized/<motor> del repo de Stable Audio 3 (código MIT)."""
    destino = dir_runtime(motor)
    if (destino / "scripts" / SCRIPT[motor]).exists():
        return destino
    carpeta = {"mlx": "mlx", "tflite": "tflite", "tensorrt": "tensorRT"}[motor]
    prefijo = f"stable-audio-3-main/optimized/{carpeta}/"
    print(f"  bajando el runtime {motor} de Stable Audio 3")
    destino.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(TARBALL, timeout=300) as r, tarfile.open(fileobj=r, mode="r|gz") as t:
        for m in t:
            if not m.name.startswith(prefijo) or m.name == prefijo or ".." in m.name or m.issym() or m.islnk():
                continue
            m.name = m.name[len(prefijo):]
            if sys.version_info >= (3, 12):
                t.extract(m, destino, filter="data")
            else:
                t.extract(m, destino)
    return destino


def preparar_entorno_base():
    """Entorno de Python del modo realista con numpy, scipy y soundfile (orquesta.py y disenar.py).
    Hace falta aunque el equipo no dé para IA."""
    py = python_entorno()
    if not (py.exists() and (v := _version(py)) and PY_MIN <= v <= PY_MAX):
        if (dir_cache() / "venv").exists():
            shutil.rmtree(dir_cache() / "venv")
        base = _python_valido()
        print(f"  creando el entorno de Python con {base}")
        subprocess.run([base, "-m", "venv", str(dir_cache() / "venv")], check=True)
        subprocess.run([str(py), "-m", "pip", "install", "-q", "--upgrade", "pip"], check=True)
    marca = dir_cache() / "venv" / "sonido-lab-base.txt"
    if not marca.exists():
        subprocess.run([str(py), "-m", "pip", "install", "-q", "numpy", "scipy", "soundfile"], check=True)
        marca.write_text("numpy scipy soundfile")
    return py


def _preparar_entorno(motor, rt):
    """El entorno de Python del modo realista (lo comparten la IA, orquesta.py y disenar.py)."""
    py = preparar_entorno_base()
    marca = dir_cache() / "venv" / "sonido-lab-motor.txt"
    if not marca.exists() or marca.read_text().strip() != motor:
        subprocess.run([str(py), "-m", "pip", "install", "-q", "-r", str(rt / "requirements.txt")], check=True)
        marca.write_text(motor)
    return py


def _pesos(py, rt, plan):
    """Descarga los pesos del plan (sin los codificadores, que solo sirven para audio-a-audio)."""
    modelos = sorted({plan["efectos"]["dit"], plan["musica"]["dit"]})
    codigo = (
        "import sys; sys.path.insert(0, 'scripts')\n"
        "from weights import DIT_BUNDLES, SHARED, ensure_local\n"
        f"items = {{rel for m in {modelos!r} for rel, _ in DIT_BUNDLES[m]}} | {{rel for rel, _ in SHARED}}\n"
        "for rel in sorted(items):\n"
        "    if 'encoder' not in rel and '/enc_' not in rel: ensure_local(rel)\n"
    )
    if plan["motor"] == "mlx":  # MLX empareja medium con SAME-L
        codigo += f"ensure_local('models/mlx/{plan['musica']['decoder'].replace('-', '_')}_decoder_f32.npz')\n"
    subprocess.run([str(py), "-c", codigo], cwd=rt, check=True)


def instalar(plan):
    motor = plan["motor"]
    rt = _bajar_runtime(motor)
    if motor == "tensorrt":
        if not buscar("bash"):
            raise SystemExit("TensorRT necesita bash (Linux o WSL2).")
        for i, m in enumerate(sorted({plan["efectos"]["dit"], plan["musica"]["dit"]})):
            subprocess.run(["bash", "install.sh", "-y", "--engines", m] + (["--no-deps"] if i else []),
                           cwd=rt, check=True)
        py = rt / ".venv" / "bin" / "python"
    else:
        py = _preparar_entorno(motor, rt)
        _pesos(py, rt, plan)
    estado = {k: plan[k] for k in ("motor", "nivel", "efectos", "musica", "ocupa_gb")}
    estado.update(python=str(py), runtime=str(rt), licencia=LICENCIA)
    (dir_cache() / "ia.json").write_text(json.dumps(estado, ensure_ascii=False, indent=2))
    return estado


def estado_instalado():
    f = dir_cache() / "ia.json"
    return json.loads(f.read_text()) if f.exists() else None


def disponible():
    e = estado_instalado()
    return bool(e and Path(e["python"]).exists() and (Path(e["runtime"]) / "scripts" / SCRIPT[e["motor"]]).exists())


# ------------------------------------------------------------------ generación

def generar(prompt, segundos=3.0, semilla=1, cfg=3.0, modelo="efectos", negativo=None, pasos=None):
    """Devuelve la ruta (en caché) de un WAV generado, sin tocar. Lanza RuntimeError si no hay IA.

    modelo: "efectos" o "musica"; el modelo concreto (sm-sfx, sm-music o medium) lo decide el nivel instalado.
    """
    if not disponible():
        raise RuntimeError("la IA local no está instalada en este equipo. Ejecuta: python3 scripts/preparar.py "
                           "--realista (si el equipo no da para IA, el modo realista usa solo las bibliotecas CC0)")
    e = estado_instalado()
    m = e[modelo]
    clave = json.dumps([prompt, round(float(segundos), 2), int(semilla), float(cfg), m["dit"], negativo, pasos])
    destino = dir_cache() / "ia" / f"{hashlib.sha1(clave.encode()).hexdigest()[:16]}.wav"
    if destino.exists():
        return destino
    destino.parent.mkdir(parents=True, exist_ok=True)
    cmd = [e["python"], f"scripts/{SCRIPT[e['motor']]}", "--prompt", prompt, "--dit", m["dit"],
           "--decoder", m["decoder"], "--seconds", str(segundos), "--seed", str(semilla), "--cfg", str(cfg),
           "--out", str(destino)]
    if negativo:
        cmd += ["--negative-prompt", negativo]
    if pasos:
        cmd += ["--steps", str(pasos)]
    if e["motor"] == "tflite":
        cmd += ["--threads", str(os.cpu_count() or 4)]
    r = subprocess.run(cmd, cwd=e["runtime"], capture_output=True, text=True)
    if r.returncode != 0 or not destino.exists():
        raise RuntimeError(f"Stable Audio falló: {(r.stderr or r.stdout)[-600:]}")
    destino.with_suffix(".json").write_text(json.dumps(
        {"prompt": prompt, "segundos": segundos, "semilla": semilla, "cfg": cfg, "modelo": m["dit"],
         "motor": e["motor"], "negativo": negativo} | LICENCIA, ensure_ascii=False, indent=1))
    return destino


def _recortar(canales, sr, umbral_ini=-50.0, umbral_fin=-60.0, pre_ms=5, cola_ms=80):
    """Quita el silencio del principio y del final, con fundidos cortos para no cortar de golpe."""
    n = len(canales[0])
    env = [max(abs(c[i]) for c in canales) for i in range(n)]
    u_ini, u_fin = 10 ** (umbral_ini / 20), 10 ** (umbral_fin / 20)
    ini = next((i for i in range(n) if env[i] > u_ini), 0)
    fin = next((i for i in range(n - 1, -1, -1) if env[i] > u_fin), n - 1)
    a = max(0, ini - int(sr * pre_ms / 1000))
    b = min(n, fin + int(sr * cola_ms / 1000))
    salida = [array("d", c[a:b]) for c in canales]
    fi, fo = int(sr * 0.002), int(sr * cola_ms / 1000)
    for c in salida:
        m = len(c)
        for i in range(min(fi, m)):
            c[i] *= i / fi
        for i in range(min(fo, m)):
            c[m - 1 - i] *= 0.5 - 0.5 * math.cos(math.pi * i / fo)
    return salida


def _primer_evento(canales, sr, caida_db=-45.0, hueco_ms=150):
    """Corta tras el primer golpe: donde la envolvente (ventanas de 10 ms) se queda por debajo de caida_db
    respecto al pico durante hueco_ms. Para quedarse con un solo impacto cuando el modelo genera varios."""
    n, v = len(canales[0]), int(sr * 0.01)
    env = [max(max(abs(c[i]) for i in range(j, min(n, j + v))) for c in canales) for j in range(0, n, v)]
    if not env or max(env) <= 0:
        return canales
    inicio = next(k for k, e in enumerate(env) if e > max(env) * 10 ** (-30 / 20))  # primer ataque
    pico_i = max(range(inicio, min(len(env), inicio + 10)), key=lambda k: env[k])  # su pico (≤ 100 ms)
    local = env[pico_i]
    u, need, quietas = local * 10 ** (caida_db / 20), max(1, hueco_ms // 10), 0
    for k in range(pico_i + 1, len(env)):
        # otro golpe: sube más de 12 dB en 30 ms hasta un nivel alto
        if k - 3 > pico_i and env[k] > 4 * env[k - 3] and env[k] > local * 0.1:
            fin = (k - 3) * v
            return [array("d", c[:fin]) for c in canales]
        quietas = quietas + 1 if env[k] < u else 0
        if quietas >= need:
            fin = (k - need + 1) * v
            return [array("d", c[:fin]) for c in canales]
    return canales


def pulir(origen, destino, modelo="efectos", primer_golpe=False):
    """Recorta silencios y normaliza: efectos a -1 dBFS de pico, música a -14 LUFS. Pico real ≤ -1 dBTP.

    primer_golpe: deja solo el primer evento (generar largo, 6-10 s, y quedarse con un golpe suena mejor
    que pedir 1-2 s a sm-sfx, que con duraciones cortas a menudo da un retumbe sin agudos)."""
    canales, sr = leer_wav(origen)
    destino = Path(destino)
    if modelo == "efectos":
        canales = _recortar(canales, sr)
        if primer_golpe:
            canales = _recortar(_primer_evento(canales, sr), sr)
        canales = normalizar_pico(canales, -1.0)
        escribir_wav(destino, canales, sr)
    else:
        tmp = destino.with_suffix(".tmp.wav")
        escribir_wav(tmp, _recortar(canales, sr, umbral_ini=-60.0, cola_ms=300), sr)
        normalizar_lufs(tmp, destino, -14.0, -1.5)
        tmp.unlink(missing_ok=True)
        canales, sr = leer_wav(destino)
    limitar_pico_real(destino, canales, -1.0, sr)
    return destino


# ------------------------------------------------------------------ CLI

def imprimir_plan(plan):
    hw = plan["hw"]
    gpu = hw.get("gpu")
    print(f"Equipo{' (simulado)' if hw.get('simulado') else ''}: {hw['sistema']} {hw['arquitectura']}"
          f"{' en WSL2' if hw.get('wsl') else ''} · {hw['ram_gb']} GB de RAM · {hw['nucleos']} núcleos · "
          f"{hw['disco_libre_gb']} GB libres · GPU: "
          + (f"{gpu['nombre']} ({gpu['vram_gb']} GB{', cc ' + gpu['cc'] if gpu.get('cc') else ''})"
             if gpu else "ninguna"))
    if plan["motor"]:
        print(f"Elegido: nivel {plan['nivel']} con el motor {plan['motor']} · efectos {plan['efectos']['dit']} · "
              f"música {plan['musica']['dit']} ({plan['musica']['decoder']}) · ocupa ~{plan['ocupa_gb']} GB")
    else:
        print("Elegido: sin IA (solo bibliotecas CC0)")
    for m in plan["motivos"]:
        print(f"  - {m}")


def _rango(txt):
    out = []
    for parte in str(txt).split(","):
        a, _, b = parte.partition("-")
        out += list(range(int(a), int(b or a) + 1))
    return out


def main():
    if len(sys.argv) > 1 and sys.argv[1] in ("detectar", "instalar"):
        ap = argparse.ArgumentParser(prog=f"ia.py {sys.argv[1]}")
        ap.add_argument("--simular", help="solo detectar: 'sistema=Windows ram=32 gpu=nvidia vram=12 cc=8.9'")
        ap.add_argument("--json", action="store_true")
        ap.add_argument("--motor", choices=["mlx", "tflite", "tensorrt"])
        ap.add_argument("--nivel", choices=["ninguno", "pequeño", "medio"])
        a = ap.parse_args(sys.argv[2:])
        hw = simular(a.simular) if (a.simular and sys.argv[1] == "detectar") else detectar()
        plan = elegir(hw, a.motor, a.nivel)
        if a.json:
            print(json.dumps(plan, ensure_ascii=False, indent=2))
        else:
            imprimir_plan(plan)
        if sys.argv[1] == "instalar" and plan["motor"]:
            print(json.dumps(instalar(plan), ensure_ascii=False, indent=2))
        return

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("prompt", help="descripción en inglés (es lo que mejor entiende el modelo)")
    ap.add_argument("--segundos", type=float, default=3.0)
    ap.add_argument("--semillas", default="1", help="p. ej. 1-4 o 2,5,9")
    ap.add_argument("--cfg", type=float, default=3.0, help="fidelidad a la descripción (1 = libre, 3-5 = más fiel)")
    ap.add_argument("--negativo", help="lo que NO debe sonar (con --cfg distinto de 1)")
    ap.add_argument("--modelo", choices=["efectos", "musica"], default="efectos")
    ap.add_argument("--pulir", action="store_true", help="recorta silencios y normaliza")
    ap.add_argument("--primer-golpe", action="store_true", help="con --pulir: deja solo el primer evento")
    ap.add_argument("-o", "--salida", default="sonidos/ia")
    ap.add_argument("--nombre", default="ia")
    a = ap.parse_args()
    salida = Path(a.salida)
    salida.mkdir(parents=True, exist_ok=True)
    for s in _rango(a.semillas):
        try:
            ruta = generar(a.prompt, a.segundos, s, a.cfg, a.modelo, a.negativo)
        except RuntimeError as e:
            sys.exit(f"Error: {e}")
        final = salida / f"{a.nombre}_s{s}.wav"
        if a.pulir:
            pulir(ruta, final, a.modelo, a.primer_golpe)
        else:
            shutil.copyfile(ruta, final)
        print(f"  {final}")


if __name__ == "__main__":
    main()
