# Modo realista: qué modelo de IA se instala en cada equipo

`python3 scripts/preparar.py --realista` mira el equipo, elige el modelo más fuerte que cabe y lo instala
sin preguntar. Para ver qué elegiría, sin instalar nada:

```bash
python3 scripts/realista/ia.py detectar
python3 scripts/realista/ia.py detectar --simular "sistema=Windows ram=32 gpu=nvidia vram=12 cc=8.9 nucleos=16"
```

Se puede forzar con `--nivel ninguno|pequeño|medio` y `--motor mlx|tflite|tensorrt` (en `preparar.py` o
`ia.py instalar`). Lo elegido queda en `<caché>/ia.json`. `ia.generar()` lo lee, así que quien
genera solo dice `modelo="efectos"` o `"musica"`.

## Modelos

Todos son **Stable Audio 3** (Stability AI) y vienen de `stabilityai/stable-audio-3-optimized` en
Hugging Face. Ese repo **no pide cuenta ni token**. Los repos normales (`stable-audio-3-small-sfx`, `-medium`)
sí lo piden, y por eso la skill no usa la librería PyTorch `stable_audio_3`.

| Modelo | Parámetros | Para qué | Por qué |
|---|---|---|---|
| `sm-sfx` | 433 M | efectos, en todos los niveles | entrenado solo con efectos; medium es mejor en música, no en efectos |
| `sm-music` | 433 M | música, nivel pequeño | ligero, va bien en CPU |
| `medium` | 1.4 B | música, nivel medio | mejor música (más coherencia y calidad), pero pide más memoria |

Licencia: **Stability AI Community License**. El uso comercial es gratis por debajo de 1 M$ de ingresos al año
(<https://stability.ai/license>). Cada archivo generado guarda la licencia en su `.json`.

## Motores (runtimes oficiales, código MIT)

| Motor | Dónde | Acelerador | Notas |
|---|---|---|---|
| `mlx` | Mac con Apple Silicon | GPU Metal (memoria unificada) | el más rápido en Mac |
| `tflite` | Windows x64, Linux, Mac Intel | CPU (LiteRT/XNNPACK, int8) | funciona en Windows sin WSL; RAM plana de ~1–4 GB |
| `tensorrt` | Linux o WSL2 con NVIDIA | GPU CUDA | solo si hay motores ya compilados para esa GPU (hoy `sm_90` H100/H200 y `sm_120` RTX 50); compilarlos lleva ~30 min |

El runtime se baja a `<caché>/sa3/<motor>/`. Con `mlx` y `tflite` usa el entorno `<caché>/venv`
(Python 3.10–3.13; si no hay uno, lo instala con brew o winget). `tensorrt` usa su propio entorno con uv.
`<caché>` es `~/.cache/sonido-lab` (en Windows, `%LOCALAPPDATA%\sonido-lab`). Los pesos van a la caché de
Hugging Face.

## Cómo se elige

1. **Motor:** Mac Apple Silicon → `mlx`. Linux/WSL2 con NVIDIA y motores compilados para su GPU (≥ 4 GB de VRAM) →
   `tensorrt`. Cualquier otro x64/ARM → `tflite`. Windows ARM → sin IA (no hay paquetes).
2. **Nivel:**

| Nivel | Efectos | Música | Requisitos |
|---|---|---|---|
| ninguno | — | — | menos de **6 GB** de RAM, o no cabe en disco → el modo realista usa solo samples CC0 |
| pequeño | sm-sfx | sm-music | 6 GB de RAM o más (TensorRT: 4 GB de VRAM o más) |
| medio | sm-sfx | medium | **16 GB** de RAM o más; en CPU además **8 núcleos** o más (si no, medium es muy lento); en TensorRT **8 GB de VRAM** o más (medium usa hasta ~6.5 GB) |

3. **Disco:** si lo que ocupa el nivel más **1.5 GB** de margen no cabe en el disco libre, baja un nivel.

## Lo que ocupa (GB, incluido el entorno de Python)

| Motor | pequeño | medio |
|---|---|---|
| mlx (fp16; decodificador fp32) | ~3.1 | ~6.8 (medium usa el decodificador SAME-L, de 1.7 GB) |
| tflite (int8) | ~2.1 | ~3.3 (medium se decodifica con SAME-S) |
| tensorrt (fp16; estimado, incluye CUDA) | ~7.1 | ~9.8 |

Los codificadores (solo sirven para audio-a-audio) no se descargan; el runtime los baja si alguna vez se usan.

## Ejemplos

| Equipo | Resultado |
|---|---|
| Mac M2, 8 GB | mlx · pequeño (menos de 16 GB para medium) |
| Mac M-Pro/Max, 32 GB | mlx · medio |
| **Windows, 32 GB, RTX 4070 (sm_89), 16 núcleos** | **tflite · medio**: la música con medium en CPU. La GPU no se usa: el único runtime NVIDIA sin cuenta es TensorRT, que es para Linux y solo tiene motores compilados para sm_90 y sm_120 |
| Windows, 32 GB, 6 núcleos | tflite · pequeño (medium en CPU sería lento) |
| WSL2, RTX 5080 (sm_120), 16 GB de VRAM | tensorrt · medio, en GPU |
| Windows, 4 GB | sin IA: solo samples CC0 |

Solo se ha probado de verdad `mlx · pequeño` (Mac M2, 8 GB). Los caminos `tflite` y `tensorrt` siguen las
instrucciones oficiales de cada runtime, pero no se han ejecutado aquí. Medium en CPU es más lento que en GPU:
si tarda demasiado, `--nivel pequeño`.
