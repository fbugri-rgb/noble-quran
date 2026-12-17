#!/usr/bin/env python3
"""Fetches the verse for the printed materials, so it is never retyped.

    python3 tool/print_data.py      # writes print/data.json

Surah An-Nisa 4:85, in the Tanzil Uthmani text and the translation each
language uses in the app, with the translator's name for the credit line.
"""

import json
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSE = '4:85'
EDITIONS = {'en': 'en.sahih', 'nl': 'nl.siregar', 'fr': 'fr.hamidullah', 'de': 'de.bubenheim',
            'es': 'es.garcia', 'it': 'it.piccardo', 'tr': 'tr.diyanet', 'id': 'id.indonesian',
            'ru': 'ru.kuliev'}

# The API's names are short or missing ("Unknown" for Indonesian); these are
# the translator lines from the headers of Tanzil's own translation files.
TRANSLATORS = {'nl': 'Sofian S. Siregar', 'es': 'Muhammad Isa García', 'tr': 'Diyanet İşleri',
               'id': 'Kementerian Agama RI'}

ids = ','.join(['quran-uthmani', *EDITIONS.values()])
with urllib.request.urlopen(f'https://api.alquran.cloud/v1/ayah/{VERSE}/editions/{ids}', timeout=30) as r:
    data = {e['edition']['identifier']: e for e in json.load(r)['data']}
arabic = data['quran-uthmani']
out = {
    'verse': VERSE,
    'surah_ar': arabic['surah']['name'],
    'surah_en': arabic['surah']['englishName'],
    'arabic': arabic['text'],
    'translations': {code: {'text': data[ed]['text'], 'translator': TRANSLATORS.get(code, data[ed]['edition']['englishName'])}
                     for code, ed in EDITIONS.items()},
    'source': f'https://api.alquran.cloud/v1/ayah/{VERSE}/editions/{ids}',
}
(ROOT / 'print' / 'data.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
print(f'{VERSE}: {out["surah_en"]}, {len(out["translations"])} translations -> print/data.json')
