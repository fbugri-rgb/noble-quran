"""Translates the site's strings with Antigravity.

    python3 tool/translate.py nl de fr        # writes strings/<code>.json
    python3 tool/translate.py --check nl      # back-translates a sample

Run `tool/i18n.py extract` first; this reads strings/en.json and writes one
file per language beside it. Existing translations are kept, so re-running
after an English edit costs only the strings that changed.

The copy is ours, so this is a translation of our own words rather than of
anyone else's -- but the strings carry inline HTML, and a model that drops an
</a> or an <i> takes the page's markup with it. So every string is checked for
the tags it came in with, and a batch that fails is retried string by string.

Batched twenty at a time as a JSON object: the strings are short, and one call
per string would spend a five-hour quota on a page of copy.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STRINGS = ROOT / 'strings'

LANGUAGES = {
    'nl': 'Dutch', 'de': 'German', 'fr': 'French', 'es': 'Spanish',
    'it': 'Italian', 'tr': 'Turkish', 'id': 'Indonesian', 'ru': 'Russian',
}

MODEL = 'gemini-3.8-flash-low'
STRONGER = 'gemini-3.8-flash-medium'
BATCH = 20

RULES = """
- Keep every HTML tag exactly as it is: same tags, same attributes, same order.
- Do not translate anything inside a tag: class names, hrefs, ids.
- Leave Arabic script untouched.
- Keep these as they are: Quran, surah, juz, hizb, tajweed, makharij, Uthmani,
  Al-Asr, AlQuran Cloud, Quran.com, TestFlight, App Store, Google Play. Use the
  spelling for religious terms that a reader of the target language expects.
- This is a page about a Quran reading app, written plainly. Keep that register:
  no marketing language the original does not use, nothing added, nothing
  summarised away.
- Translate a heading as a heading: short, no final full stop unless it has one.
"""


def agy(prompt: str, model: str, timeout_s: int = 600) -> str | None:
    try:
        result = subprocess.run(
            ['agy', '-p', 'Do NOT run any shell commands and do not use any tools.\n\n' + prompt,
             '--output-format', 'json', '--model', model, '--print-timeout', f'{timeout_s}s'],
            capture_output=True, text=True, timeout=timeout_s + 120,
        )
    except subprocess.TimeoutExpired:
        return None
    if result.returncode != 0:
        print(f'      ! {model}: {(result.stderr or result.stdout)[:120].strip()}', flush=True)
        return None
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError:
        return None
    return (payload.get('response') or '').strip() if payload.get('status') == 'SUCCESS' else None


def tags(text: str) -> list[str]:
    return re.findall(r'<[^>]+>', text)


def parse_json(answer: str) -> dict | None:
    """The model sometimes wraps its JSON in a fence or a sentence."""
    fenced = re.search(r'```(?:json)?\s*(.*?)```', answer, re.S)
    candidate = fenced.group(1) if fenced else answer
    start, end = candidate.find('{'), candidate.rfind('}')
    if start < 0 or end < 0:
        return None
    try:
        parsed = json.loads(candidate[start:end + 1])
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) else None


def translate_batch(items: list[str], language: str, model: str) -> dict[str, str]:
    numbered = {str(i): text for i, text in enumerate(items)}
    answer = agy(
        f'Translate each value into {language}.\n{RULES}\n'
        'Answer with a JSON object using exactly the same keys, and nothing else.\n\n'
        + json.dumps(numbered, ensure_ascii=False, indent=1),
        model,
    )
    if not answer:
        return {}
    parsed = parse_json(answer) or {}
    out: dict[str, str] = {}
    for key, english in numbered.items():
        rendered = parsed.get(key)
        if not isinstance(rendered, str) or not rendered.strip():
            continue
        if tags(rendered) != tags(english):
            print(f'      tags changed, dropping: {english[:50]}...', flush=True)
            continue
        out[english] = rendered.strip()
    return out


def translate(code: str) -> None:
    language = LANGUAGES[code]
    english = json.loads((STRINGS / 'en.json').read_text())
    path = STRINGS / f'{code}.json'
    done = json.loads(path.read_text()) if path.exists() else {}

    todo = [text for text in english if text not in done]
    if not todo:
        print(f'{code}: nothing new')
        return
    print(f'{code} ({language}): {len(todo)} strings')

    for start in range(0, len(todo), BATCH):
        batch = todo[start:start + BATCH]
        got = translate_batch(batch, language, MODEL)
        missing = [text for text in batch if text not in got]
        if missing:
            # One retry, stronger, and one string at a time: a batch usually
            # fails because of a single awkward string, not all twenty.
            for text in missing:
                got.update(translate_batch([text], language, STRONGER))
        done.update(got)
        path.write_text(json.dumps(done, ensure_ascii=False, indent=1))
        still = [t for t in batch if t not in done]
        print(f'  {min(start + BATCH, len(todo))}/{len(todo)}'
              + (f'  ({len(still)} left behind)' if still else ''), flush=True)

    left = [text for text in english if text not in done]
    print(f'{code}: {len(done)}/{len(english)} translated'
          + (f', {len(left)} still English' if left else ''))


def check(code: str, sample: int = 8) -> None:
    """Back-translate a sample and print both, for a person to read."""
    english = list(json.loads((STRINGS / 'en.json').read_text()))
    done = json.loads((STRINGS / f'{code}.json').read_text())
    longest = sorted((t for t in english if t in done), key=len, reverse=True)[:sample]
    for text in longest:
        back = agy(f'Translate this {LANGUAGES[code]} text into English, literally. Output '
                   f'only the English.\n\n{done[text]}', STRONGER)
        print('\n--- original\n' + re.sub(r'<[^>]+>', '', text)[:400])
        print('--- back\n' + re.sub(r'<[^>]+>', '', back or '(no answer)')[:400])


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    if '--check' in sys.argv:
        for code in args:
            check(code)
        return
    for code in args or sorted(LANGUAGES):
        translate(code)


if __name__ == '__main__':
    main()
