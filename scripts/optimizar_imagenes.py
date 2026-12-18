#!/usr/bin/env python3
"""Optimiza imágenes a WebP ligero (fase 2: interiores de storycard/).

Uso:
    pip install Pillow
    python scripts/optimizar_imagenes.py storycard --reescribir-referencias
    python scripts/optimizar_imagenes.py storycard --reescribir-referencias --borrar-originales

- Convierte .png/.jpg/.jpeg a .webp junto al original (ancho máx. 1024 px,
  calidad 80, método rápido; fondos/cabeceras hasta 1600 px).
  Conserva la transparencia cuando la imagen la tiene.
- Es idempotente: si el .webp ya existe y es válido, no lo regenera.
- Con --reescribir-referencias cambia las referencias .png/.jpg por .webp
  en los .html/.json de la raíz, data/ y secretos/ (incluye reproductor.html
  y su ruta dinámica storycard/{carpeta}/portadamovil.png), solo cuando el
  .webp correspondiente existe. Nunca toca scripts/ ni .github/.
- Con --borrar-originales borra SOLO los originales cuyo .webp existe y es
  válido. Sin esa opción no borra nada.
- Al final registra cuántas imágenes convirtió y los MB antes/después.
"""
import argparse
import os
import re
import sys
from pathlib import Path
from urllib.parse import quote

from PIL import Image

EXTS = {".png", ".jpg", ".jpeg"}


def webp_valido(ruta: Path) -> bool:
    try:
        if ruta.stat().st_size < 100:
            return False
        with Image.open(ruta) as im:
            return im.format == "WEBP" and im.width > 0 and im.height > 0
    except Exception:
        return False


def convertir(origen: Path, destino: Path, ancho_max: int, calidad: int) -> None:
    nombre = origen.name.lower()
    limite = 1600 if nombre.startswith(("fondo", "cabecera")) else ancho_max
    with Image.open(origen) as im:
        im.load()
        if im.width > limite:
            im = im.resize(
                (limite, max(1, round(im.height * limite / im.width))),
                Image.LANCZOS,
            )
        tiene_alfa = im.mode in ("RGBA", "LA") or (
            im.mode == "P" and "transparency" in im.info
        )
        im = im.convert("RGBA" if tiene_alfa else "RGB")
        tmp = destino.with_suffix(".webp.tmp")
        im.save(tmp, "WEBP", quality=calidad, method=4)
    os.replace(tmp, destino)
    if not webp_valido(destino):
        raise RuntimeError(f"el WebP generado no es válido: {destino}")


def buscar_originales(raiz: Path, carpetas):
    for carpeta in carpetas:
        base = raiz / carpeta
        if not base.is_dir():
            print(f"⚠️  Carpeta no encontrada, se omite: {carpeta}")
            continue
        for ruta in sorted(base.rglob("*")):
            if ruta.is_file() and ruta.suffix.lower() in EXTS:
                yield ruta


def archivos_referencias(raiz: Path):
    vistos = set()
    candidatos = list(raiz.glob("*.html")) + list(raiz.glob("*.json"))
    for sub in ("data", "secretos"):
        base = raiz / sub
        if base.is_dir():
            candidatos += list(base.rglob("*.html")) + list(base.rglob("*.json"))
    for ruta in candidatos:
        if ruta.is_file() and ruta not in vistos:
            vistos.add(ruta)
            yield ruta


def reescribir_referencias(raiz: Path, mapa: dict) -> int:
    """mapa: ruta relativa original (con /) -> ruta relativa .webp."""
    if not mapa:
        return 0
    # Variantes tal como pueden aparecer escritas en HTML/JSON
    variantes = {}
    for original, destino in mapa.items():
        for v in {original, "./" + original, quote(original)}:
            variantes[v] = destino if not v.startswith("./") else "./" + destino
            if v == quote(original) and v != original:
                variantes[v] = quote(destino)
    # Ruta dinámica de reproductor.html: storycard/${folder}/portadamovil.png
    hay_portadamovil = any(
        o.endswith("/portadamovil.png") or o.endswith("/portadamovil.jpg")
        for o in mapa
    )
    cambiados = 0
    for archivo in archivos_referencias(raiz):
        try:
            texto = archivo.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError) as e:
            print(f"⚠️  No se pudo leer {archivo}: {e}")
            continue
        antes = texto
        for original in sorted(variantes, key=len, reverse=True):
            if original in texto:
                texto = texto.replace(original, variantes[original])
        if hay_portadamovil:
            texto = texto.replace(
                "/portadamovil.png`", "/portadamovil.webp`"
            ).replace("/portadamovil.jpg`", "/portadamovil.webp`")
        if texto != antes:
            archivo.write_text(texto, encoding="utf-8")
            cambiados += 1
            print(f"  referencias actualizadas: {archivo.relative_to(raiz)}")
    return cambiados


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("carpetas", nargs="*", default=["storycard"])
    ap.add_argument("--reescribir-referencias", action="store_true",
                    help="actualiza referencias .png/.jpg a .webp en HTML/JSON")
    ap.add_argument("--reescribir-html", action="store_true",
                    help="alias de --reescribir-referencias (compatibilidad fase 1)")
    ap.add_argument("--borrar-originales", action="store_true",
                    help="borra los originales ya convertidos a WebP válido")
    ap.add_argument("--ancho-max", type=int, default=1024)
    ap.add_argument("--calidad", type=int, default=80)
    ap.add_argument("--raiz", default=".",
                    help="raíz del repositorio (defecto: carpeta actual)")
    args = ap.parse_args(argv)
    raiz = Path(args.raiz).resolve()
    reescribir = args.reescribir_referencias or args.reescribir_html

    originales = list(buscar_originales(raiz, args.carpetas))
    mapa = {}
    convertidas = ya_existian = fallos = 0
    bytes_antes = bytes_despues = 0
    for origen in originales:
        destino = origen.with_suffix(".webp")
        rel_o = origen.relative_to(raiz).as_posix()
        rel_d = destino.relative_to(raiz).as_posix()
        try:
            if webp_valido(destino):
                ya_existian += 1
            else:
                convertir(origen, destino, args.ancho_max, args.calidad)
                convertidas += 1
        except Exception as e:
            fallos += 1
            print(f"❌ {rel_o}: {e}")
            continue
        mapa[rel_o] = rel_d
        bytes_antes += origen.stat().st_size
        bytes_despues += destino.stat().st_size

    archivos_cambiados = reescribir_referencias(raiz, mapa) if reescribir else 0

    borrados = 0
    if args.borrar_originales:
        for rel_o, rel_d in mapa.items():
            origen, destino = raiz / rel_o, raiz / rel_d
            if origen.exists() and webp_valido(destino):
                origen.unlink()
                borrados += 1

    mb = lambda b: b / 1_000_000
    print(f"\nImágenes encontradas: {len(originales)}")
    print(f"Convertidas ahora: {convertidas} · ya existían en WebP: {ya_existian} · fallos: {fallos}")
    print(f"Peso originales: {mb(bytes_antes):.1f} MB -> WebP: {mb(bytes_despues):.1f} MB"
          + (f" (-{100 * (1 - bytes_despues / bytes_antes):.1f} %)" if bytes_antes else ""))
    if reescribir:
        print(f"Archivos con referencias actualizadas: {archivos_cambiados}")
    if args.borrar_originales:
        print(f"Originales borrados: {borrados}")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
