"""Página para escuchar los sonidos generados, con su informe y espectrograma, y dejar comentarios.

Uso:
  python3 demo.py sonidos/efectos sonidos/musica -o sonidos/index.html --titulo "Sonidos del juego"

Lee <carpeta>/revision/informe.json (ejecuta antes revisar.py). La página no necesita servidor:
ábrela con doble clic. Cada sonido tiene un campo de comentario; el botón «Copiar comentarios»
deja en el portapapeles un texto listo para pegárselo a Claude.
"""
import argparse
import html
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from revisar import EXT  # noqa: E402

PREFERENCIA = [".mp3", ".ogg", ".m4a", ".opus", ".wav", ".flac", ".aif", ".aiff"]


def recoger(carpeta):
    carpeta = Path(carpeta)
    informe = {}
    ruta_inf = carpeta / "revision" / "informe.json"
    if ruta_inf.exists():
        informe = json.loads(ruta_inf.read_text(encoding="utf-8"))
    por_nombre = {}
    for x in sorted(carpeta.iterdir()):
        if x.suffix.lower() in EXT:
            por_nombre.setdefault(x.stem, []).append(x)
    sonidos = []
    for nombre, archivos in por_nombre.items():
        archivos.sort(key=lambda p: PREFERENCIA.index(p.suffix.lower()) if p.suffix.lower() in PREFERENCIA else 99)
        fuentes = carpeta / f"{nombre}.fuentes.json"
        sonidos.append({"nombre": nombre, "audio": archivos[0], "formatos": [p.suffix[1:] for p in archivos],
                        "info": informe.get(nombre, {}), "imagen": carpeta / "revision" / f"{nombre}.png",
                        "fuentes": json.loads(fuentes.read_text(encoding="utf-8")) if fuentes.exists() else None})
    return sonidos


def fila(clave, valor):
    return f"<tr><th>{html.escape(clave)}</th><td>{html.escape(str(valor))}</td></tr>" if valor not in (None, "") else ""


def tarjeta(s, i, base):
    info = s["info"]
    rel = lambda p: html.escape(Path(os.path.relpath(p, base)).as_posix())  # noqa: E731
    t = info.get("tono") or {}
    tono = ""
    if t.get("final_nota"):
        tono = f"{t['inicio_nota']} → {t['final_nota']} ({t.get('tendencia', '')})"
    elif t.get("inicio_nota"):
        tono = t["inicio_nota"]
    son = f"{info['lufs']} LUFS" if info.get("lufs") is not None else (f"RMS {info.get('rms_dbfs')} dBFS" if info else "")
    energia = info.get("energia_%") or {}
    barras = "".join(
        f'<span class="banda" style="flex:{max(v, 1)}" title="{html.escape(k)}: {v}%">{v}%</span>'
        for k, v in energia.items())
    tabla = "".join([
        fila("Duración", f"{info.get('duracion_s')} s" if info else ""),
        fila("Pico", f"{info.get('pico_dbfs')} dBFS" if info else ""),
        fila("Sonoridad", son),
        fila("Tono", tono),
        fila("Brillo", f"{info.get('brillo_hz')} Hz" if info.get("brillo_hz") else ""),
        fila("Ataque", f"{info.get('ataque_ms')} ms" if info.get("ataque_ms") is not None else ""),
        fila("Formatos", ", ".join(s["formatos"])),
    ])
    avisos = "".join(f"<li>{html.escape(a)}</li>" for a in info.get("avisos", []))
    img = (f'<a href="{rel(s["imagen"])}" target="_blank"><img loading="lazy" src="{rel(s["imagen"])}" '
           f'alt="Espectrograma de {html.escape(s["nombre"])}"></a>') if s["imagen"].exists() else ""
    tecla = f'<kbd>{i + 1}</kbd>' if i < 9 else ""
    origen = ""
    if s.get("fuentes"):  # modo realista: de dónde sale cada capa y con qué licencia
        items = "".join(f"<li>{html.escape(c['fuente'])} · {html.escape(c.get('biblioteca', c.get('nombre', '')))} "
                        f"({html.escape(c.get('licencia', ''))})</li>" for c in s["fuentes"].get("capas", []))
        origen = f'<details class="fuentes"><summary>Fuentes y licencias</summary><ul>{items}</ul></details>'

    return f"""
<article class="tarjeta" data-nombre="{html.escape(s['nombre'])}">
  <header><button class="tocar" aria-label="Reproducir {html.escape(s['nombre'])}">▶</button>
    <h2>{html.escape(s['nombre'])}</h2>{'<span class="etiqueta">bucle</span>' if info.get("bucle") else ""}{tecla}</header>
  <audio preload="auto" src="{rel(s['audio'])}"{" loop" if info.get("bucle") else ""}></audio>
  <table>{tabla}</table>
  {'<div class="bandas" aria-label="Energía: graves, medios, medios-agudos, agudos">' + barras + '</div>' if barras else ''}
  {'<ul class="avisos">' + avisos + '</ul>' if avisos else ''}
  {origen}
  {img}
  <input class="nota" placeholder="Comentario para Claude (p. ej. más grave, más corto)">
</article>"""


PLANTILLA = """<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{titulo}</title>
<style>
:root {{ color-scheme: dark; --fondo:#0f1016; --panel:#191b24; --borde:#2a2d3a; --texto:#e8e9ef; --suave:#9a9db0; --acento:#5ec8ff; --aviso:#ffb454; }}
* {{ box-sizing: border-box; }}
body {{ margin:0; font:15px/1.45 system-ui, -apple-system, "Segoe UI", sans-serif; background:var(--fondo); color:var(--texto); }}
main {{ max-width:1280px; margin:0 auto; padding:28px 20px 80px; }}
h1 {{ font-size:26px; margin:0 0 4px; }}
.sub {{ color:var(--suave); margin:0 0 20px; }}
.barra {{ display:flex; gap:10px; flex-wrap:wrap; margin-bottom:22px; }}
button {{ font:inherit; background:var(--panel); color:var(--texto); border:1px solid var(--borde); border-radius:8px; padding:8px 14px; cursor:pointer; }}
button:hover {{ border-color:var(--acento); }}
section h3 {{ font-size:13px; letter-spacing:.08em; text-transform:uppercase; color:var(--suave); margin:26px 0 10px; }}
.rejilla {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(360px,1fr)); gap:14px; }}
.tarjeta {{ background:var(--panel); border:1px solid var(--borde); border-radius:12px; padding:14px; display:flex; flex-direction:column; gap:10px; }}
.tarjeta.sonando {{ border-color:var(--acento); box-shadow:0 0 0 1px var(--acento); }}
.tarjeta header {{ display:flex; align-items:center; gap:10px; }}
.tarjeta h2 {{ font-size:17px; margin:0; flex:1; }}
.tocar {{ width:40px; height:40px; border-radius:50%; padding:0; font-size:15px; background:var(--acento); color:#071018; border:none; }}
.etiqueta {{ font-size:11px; color:#071018; background:#7de0a8; border-radius:5px; padding:1px 7px; }}
kbd {{ font:12px ui-monospace, monospace; color:var(--suave); border:1px solid var(--borde); border-radius:5px; padding:1px 6px; }}
table {{ border-collapse:collapse; font-size:13px; }}
th {{ text-align:left; color:var(--suave); font-weight:500; padding:1px 12px 1px 0; white-space:nowrap; }}
.bandas {{ display:flex; height:18px; border-radius:5px; overflow:hidden; font-size:10px; }}
.banda {{ display:flex; align-items:center; justify-content:center; color:#071018; min-width:0; overflow:hidden; }}
.banda:nth-child(1) {{ background:#7c6cff; }} .banda:nth-child(2) {{ background:#5ec8ff; }}
.banda:nth-child(3) {{ background:#7de0a8; }} .banda:nth-child(4) {{ background:#ffd36e; }}
.fuentes {{ font-size:12px; opacity:.85; }} .fuentes ul {{ margin:4px 0 0; padding-left:18px; }}
.avisos {{ margin:0; padding-left:18px; color:var(--aviso); font-size:13px; }}
img {{ width:100%; border-radius:6px; display:block; }}
.nota {{ font:inherit; font-size:14px; background:var(--fondo); color:var(--texto); border:1px solid var(--borde); border-radius:8px; padding:8px 10px; }}
.leyenda {{ color:var(--suave); font-size:13px; margin-top:28px; }}
#copiado {{ color:var(--acento); align-self:center; }}
#texto-copia {{ width:100%; font:13px ui-monospace, monospace; background:var(--panel); color:var(--texto); border:1px solid var(--acento); border-radius:8px; padding:10px; margin:-8px 0 18px; }}
</style></head>
<body><main>
<h1>{titulo}</h1>
<p class="sub">{subtitulo}</p>
<div class="barra">
  <button id="todos">▶ Escuchar todos</button>
  <button id="parar">■ Parar</button>
  <button id="copiar">Copiar comentarios para Claude</button>
  <span id="copiado" role="status"></span>
</div>
<textarea id="texto-copia" hidden rows="5" aria-label="Comentarios para copiar"></textarea>
{secciones}
<p class="leyenda">Teclas 1–9: reproducir · Espacio: parar. Espectrograma: tiempo en horizontal, frecuencia en vertical (Hz),
el color es la intensidad. Barras de energía: graves (&lt;250 Hz), medios, medios-agudos y agudos (&gt;6 kHz).</p>
</main>
<script>
const tarjetas = [...document.querySelectorAll('.tarjeta')];
let cola = [];
function parar() {{ cola = []; tarjetas.forEach(t => {{ const a = t.querySelector('audio'); a.pause(); a.currentTime = 0; t.classList.remove('sonando'); }}); }}
function tocar(t, alAcabar) {{
  parar(); const a = t.querySelector('audio'); t.classList.add('sonando');
  a.onended = () => {{ t.classList.remove('sonando'); if (alAcabar) alAcabar(); }};
  a.play();
}}
tarjetas.forEach(t => t.querySelector('.tocar').addEventListener('click', () => tocar(t)));
document.getElementById('parar').onclick = parar;
document.getElementById('todos').onclick = () => {{
  const lista = [...tarjetas];
  const siguiente = () => {{ const t = lista.shift(); if (t) setTimeout(() => tocar(t, siguiente), 350); }};
  parar(); siguiente();
}};
document.addEventListener('keydown', e => {{
  if (e.target.tagName === 'INPUT') return;
  if (e.key === ' ') {{ e.preventDefault(); parar(); }}
  const n = parseInt(e.key, 10); if (n >= 1 && n <= 9 && tarjetas[n - 1]) tocar(tarjetas[n - 1]);
}});
const clave = 'sonido-lab:' + location.pathname;
const guardadas = JSON.parse(localStorage.getItem(clave) || '{{}}');
tarjetas.forEach(t => {{
  const i = t.querySelector('.nota'); i.value = guardadas[t.dataset.nombre] || '';
  i.addEventListener('input', () => {{ guardadas[t.dataset.nombre] = i.value; localStorage.setItem(clave, JSON.stringify(guardadas)); }});
}});
document.getElementById('copiar').onclick = async () => {{
  const lineas = tarjetas.map(t => [t.dataset.nombre, t.querySelector('.nota').value.trim()]).filter(x => x[1]);
  const texto = lineas.length ? 'Comentarios sobre los sonidos:\\n' + lineas.map(([n, c]) => '- ' + n + ': ' + c).join('\\n')
                              : 'Todos los sonidos me valen.';
  const estado = document.getElementById('copiado');
  try {{ await navigator.clipboard.writeText(texto); estado.textContent = 'Copiado (' + lineas.length + ' comentarios)'; }}
  catch (e) {{
    const caja = document.getElementById('texto-copia'); caja.hidden = false; caja.value = texto; caja.focus(); caja.select();
    estado.textContent = 'Cópialo del cuadro (Cmd/Ctrl+C)';
  }}
}};
</script>
</body></html>"""


def main():
    ap = argparse.ArgumentParser(description="Crea una página HTML para escuchar y comentar los sonidos.")
    ap.add_argument("carpetas", nargs="+")
    ap.add_argument("-o", "--salida", help="ruta del HTML (por defecto <primera carpeta>/index.html)")
    ap.add_argument("--titulo", default="Sonidos")
    ap.add_argument("--subtitulo", default="Generados con sonido-lab. Escucha cada uno y deja un comentario si algo no te encaja.")
    a = ap.parse_args()
    salida = Path(a.salida) if a.salida else Path(a.carpetas[0]) / "index.html"
    base = salida.parent.resolve()
    bloques = []
    n = 0
    for c in a.carpetas:
        sonidos = recoger(c)
        if not sonidos:
            continue
        tarjetas = "".join(tarjeta(s, n + i, base) for i, s in enumerate(
            [{**s, "audio": s["audio"].resolve(), "imagen": s["imagen"].resolve()} for s in sonidos]))
        n += len(sonidos)
        bloques.append(f'<section><h3>{html.escape(Path(c).name)}</h3><div class="rejilla">{tarjetas}</div></section>')
    salida.parent.mkdir(parents=True, exist_ok=True)
    salida.write_text(PLANTILLA.format(titulo=html.escape(a.titulo), subtitulo=html.escape(a.subtitulo),
                                       secciones="".join(bloques)), encoding="utf-8")
    print(f"Página creada: {salida} ({n} sonidos)")


if __name__ == "__main__":
    main()
