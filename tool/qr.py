#!/usr/bin/env python3
"""Makes the QR codes for the share link, one per language.

    python3 tool/qr.py

Each code opens <lang>/app.html, which sends a phone on to its own store, so
one sticker serves iPhone and Android alike. Error correction is set to the
highest level (H, 30%), which is what lets the app icon sit in the middle of
the printed code without breaking it. Every code is decoded again after it is
written, and the script stops if any does not read back as its own address.
"""

from pathlib import Path

import cv2
import segno

ROOT = Path(__file__).resolve().parents[1]
SITE = 'https://fbugri-rgb.github.io/noble-quran/'
LANGS = ['en', 'nl', 'fr', 'de', 'es', 'it', 'tr', 'id', 'ru']
INK = '#1a0f0a'


def url(code: str) -> str:
    return SITE + ('' if code == 'en' else f'{code}/') + 'app.html'


def main() -> None:
    out = ROOT / 'img' / 'qr'
    out.mkdir(parents=True, exist_ok=True)
    for code in LANGS:
        qr = segno.make(url(code), error='h')
        qr.save(out / f'qr-{code}.svg', scale=10, border=4, dark=INK, light='#ffffff', xmldecl=False)
        png = out / f'qr-{code}.png'
        qr.save(png, scale=20, border=4, dark=INK, light='#ffffff')
        read, _, _ = cv2.QRCodeDetector().detectAndDecode(cv2.imread(str(png)))
        if read != url(code):
            raise SystemExit(f'{png.name} reads back as {read!r}, not {url(code)}')
        print(f'{code}: version {qr.version}, reads back -> {read}')


if __name__ == '__main__':
    main()
