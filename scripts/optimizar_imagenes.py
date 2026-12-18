#!/usr/bin/env python3
"""Optimiza imágenes a WebP (fase futura: interiores de storycard/).

Uso:
    pip install Pillow
    python scripts/optimizar_imagenes.py storycard            # solo convierte
    python scripts/optimizar_imagenes.py storycard --reescribir-html

- Convierte .png/.jpg a .webp junto al original (no borra el original).
- Ancho máximo 800 px (1600 si el nombre empieza por "fondo" o "cabecera").
- Calidad 80, conserva transparencia.
- Con --reescribir-html cambia referencias .png/.jpg por .webp en los .html
  de la raíz, solo cuando el .webp existe.
Revisa el resultado antes de subirlo: este script no sube nada a GitHub.
"""
import os, re, sys, glob
from PIL import Image

def convertir(carpeta):
    hechas = []
    for ruta in glob.glob(os.path.join(carpeta, '**', '*'), recursive=True):
        if not ruta.lower().endswith(('.png', '.jpg', '.jpeg')):
            continue
        destino = re.sub(r'\.(png|jpg|jpeg)$', '.webp', ruta, flags=re.I)
        if os.path.exists(destino):
            continue
        nombre = os.path.basename(ruta).lower()
        ancho_max = 1600 if nombre.startswith(('fondo', 'cabecera')) else 800
        im = Image.open(ruta)
        if im.width > ancho_max:
            im = im.resize((ancho_max, round(im.height * ancho_max / im.width)), Image.LANCZOS)
        im = im.convert('RGBA' if im.mode in ('RGBA', 'LA', 'P') else 'RGB')
        im.save(destino, 'WEBP', quality=80, method=4)
        hechas.append((ruta, destino))
        print(ruta, '->', destino,
              f"{os.path.getsize(ruta)//1024} KB -> {os.path.getsize(destino)//1024} KB")
    return hechas

def reescribir_html(hechas):
    for html in glob.glob('*.html'):
        t = open(html, encoding='utf-8').read()
        original = t
        for ruta, destino in hechas:
            t = t.replace(ruta.replace(os.sep, '/'), destino.replace(os.sep, '/'))
        if t != original:
            open(html, 'w', encoding='utf-8').write(t)
            print('actualizado', html)

if __name__ == '__main__':
    carpetas = [a for a in sys.argv[1:] if not a.startswith('--')] or ['storycard']
    todas = []
    for c in carpetas:
        todas += convertir(c)
    if '--reescribir-html' in sys.argv:
        reescribir_html(todas)
    print(f'Total convertidas: {len(todas)}')
