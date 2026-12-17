"""Pulls the readable text out of the English pages, and puts translations back.

    python3 tool/i18n.py extract              # writes strings/en.json
    python3 tool/i18n.py build nl de fr       # writes nl/, de/, fr/

The site was three hand-written pages with no build step, and that was worth
keeping for as long as there was one language. There are nine now, so the
English pages stay the source and everything else is generated from them: the
markup is never duplicated, and a change to the English copy reaches every
language by re-running this.

What is translated: the text between tags, and the handful of attributes a
reader actually sees -- the title, the meta description, the Open Graph and
Twitter copy, `alt`, `title`, `aria-label`, `placeholder`, `content` on the
description metas.

What is not: anything inside <script> or <style>, the Arabic of Al-Asr and its
tajweed markup, single punctuation, numbers, and URLs. The script strings that
the reader sees -- the metals, the worked steps -- are named in SCRIPT_STRINGS
and swapped by exact match, because they live in arrays a parser has no way to
recognise as prose.

Keys are the English text itself. It makes the strings file readable, it means
two identical sentences share a translation, and a changed sentence shows up as
a new key rather than silently keeping the old translation.
"""

from __future__ import annotations

import html
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STRINGS = ROOT / 'strings'
PAGES = ['index.html', 'privacy.html', 'support.html', 'app.html', 'spread.html']

SKIP_TAGS = {'script', 'style'}

# Attributes whose value a reader sees.
TEXT_ATTRS = {'alt', 'title', 'aria-label', 'placeholder'}

# <meta> and <html> attributes handled by name rather than by attribute.
META_TRANSLATED = {'description', 'og:title', 'og:description', 'og:image:alt',
                   'twitter:title', 'twitter:description', 'og:site_name'}

# Text the page's own script prints. Swapped by exact match on quoted strings.
SCRIPT_STRINGS = [
    'Iron', 'Bronze', 'Silver', 'Gold', 'Platinum',
    'Raw', 'Cleaned', 'Filed', 'Burnished', 'Polished', 'Mirrored', 'Radiant',
    # With its spaces, because it is a label the script glues a number onto.
    # Listing the bare word here once renamed getElementById('days') to
    # getElementById('dagen'), the scrubber stopped existing, and the page's
    # whole script died on the line after it -- which looked like a blank hero
    # and no error anyone could see.
    ' · day ',
]

# Arguments to DOM lookups. A translation that changes one of these silently
# breaks the page, so the build compares them before and after and refuses.
DOM_LOOKUP = re.compile(r"(?:getElementById|querySelector(?:All)?)\(\s*(['\"])(.*?)\1")

ARABIC = re.compile(r'[؀-ۿ]')


def is_prose(text: str) -> bool:
    stripped = text.strip()
    if len(stripped) < 2:
        return False
    if ARABIC.search(stripped):
        return False
    if not re.search(r'[A-Za-z]{2}', stripped):
        return False
    if stripped.startswith(('http://', 'https://', '//')):
        return False
    return True


# A block whose contents are one unit of prose. Inline tags inside it -- a
# link, an emphasis, a <bdi> around an Arabic letter -- travel with the text,
# the way they did for the surah introductions, because a sentence chopped at
# every <a> gives a translator "and" on its own and no way to place it.
BLOCK_TAGS = {'p', 'h1', 'h2', 'h3', 'h4', 'li', 'dt', 'dd', 'figcaption',
              'summary', 'button', 'label', 'blockquote', 'th', 'caption',
              'title', 'option', 'small'}


class Extractor(HTMLParser):
    """Rebuilds the document verbatim, swapping only what a reader reads."""

    def __init__(self, translate=None):
        super().__init__(convert_charrefs=False)
        self.out: list[str] = []
        self.found: list[str] = []
        self.skip = 0
        # Tags opened with data-nt: the language switcher this script writes
        # into the English pages itself. Without this it is extracted on the
        # next run, and the build reports nine strings still in English that
        # were never meant to be translated at all.
        self._nt: list[str] = []
        self._blocks: list[dict] = []
        self._translate = translate or (lambda text: text)

    def _swap(self, text: str) -> str:
        self.found.append(text.strip())
        return self._translate(text.strip())

    def _emit(self, token: str) -> None:
        self.out.append(token)

    def handle_starttag(self, tag, attrs):
        if tag in SKIP_TAGS or any(name == 'data-nt' for name, _ in attrs):
            self.skip += 1
            self._nt.append(tag)
        if tag in BLOCK_TAGS and not self.skip:
            for block in self._blocks:
                block['nested'] = True
        rebuilt = []
        names = dict(attrs)
        for name, value in attrs:
            if value is None:
                rebuilt.append(name)
                continue
            new = value
            if name in TEXT_ATTRS and is_prose(value):
                new = self._swap(value)
            elif tag == 'meta' and name == 'content':
                key = names.get('name') or names.get('property') or ''
                if key in META_TRANSLATED and is_prose(value):
                    new = self._swap(value)
            # An attribute nobody touched is written back as it was found. The
            # parser hands values already unescaped, so escaping them again
            # turns every `&` in a font URL into `&amp;` -- valid, but a diff
            # against the English page that is all noise and no signal.
            written = html.escape(new, quote=True) if new != value else value.replace('"', '&quot;')
            rebuilt.append(f'{name}="{written}"')
        self._emit(f'<{tag}{" " if rebuilt else ""}{" ".join(rebuilt)}>')
        if tag in BLOCK_TAGS and not self.skip:
            self._blocks.append({'tag': tag, 'start': len(self.out), 'nested': False})

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if self._blocks and self._blocks[-1]['start'] == len(self.out):
            self._blocks.pop()
        self.out[-1] = self.out[-1][:-1] + '/>'

    def handle_endtag(self, tag):
        if (tag in SKIP_TAGS or (self._nt and self._nt[-1] == tag)) and self.skip:
            self.skip -= 1
            if self._nt and self._nt[-1] == tag:
                self._nt.pop()
        if tag in BLOCK_TAGS and self._blocks and self._blocks[-1]['tag'] == tag:
            block = self._blocks.pop()
            inner = ''.join(self.out[block['start']:])
            if not block['nested'] and is_prose(inner):
                leading = inner[:len(inner) - len(inner.lstrip())]
                trailing = inner[len(inner.rstrip()):]
                del self.out[block['start']:]
                self._emit(leading + self._swap(inner) + trailing)
        self._emit(f'</{tag}>')

    def handle_data(self, data):
        # Inside a block being gathered, or inside a script: kept verbatim here
        # and picked up (or not) when the block closes.
        if self.skip or self._blocks or not is_prose(data):
            self._emit(data)
            return
        leading = data[:len(data) - len(data.lstrip())]
        trailing = data[len(data.rstrip()):]
        self._emit(leading + self._swap(data) + trailing)

    def handle_comment(self, data):
        self._emit(f'<!--{data}-->')

    def handle_decl(self, decl):
        self._emit(f'<!{decl}>')

    def handle_entityref(self, name):
        self._emit(f'&{name};')

    def handle_charref(self, name):
        self._emit(f'&#{name};')

    def result(self) -> str:
        return ''.join(self.out)


def extract() -> dict[str, str]:
    found: dict[str, str] = {}
    for page in PAGES:
        parser = Extractor()
        parser.feed((ROOT / page).read_text())
        for text in parser.found:
            found[text] = text
    for text in SCRIPT_STRINGS:
        found[text] = text
    return found


SITE = 'https://fbugri-rgb.github.io/noble-quran/'

# Shown in the switcher, in the language itself: a reader looking for their own
# language is looking for the word they call it by, not the English for it.
LANGUAGE_NAMES = {
    'en': 'English', 'nl': 'Nederlands', 'de': 'Deutsch', 'fr': 'Français',
    'es': 'Español', 'it': 'Italiano', 'tr': 'Türkçe', 'id': 'Bahasa Indonesia',
    'ru': 'Русский',
}


def languages_built() -> list[str]:
    return ['en'] + sorted(p.stem for p in STRINGS.glob('*.json') if p.stem != 'en')


def alternates(page: str, languages: list[str]) -> str:
    """hreflang for every language, and x-default for the English root.

    Without these a search engine treats the nine pages as nine near-duplicates
    and picks one; with them it knows they are the same page in different
    languages and serves the reader the one they can read.
    """
    lines = []
    for code in languages:
        href = SITE + ('' if code == 'en' else f'{code}/') + ('' if page == 'index.html' else page)
        lines.append(f'<link rel="alternate" hreflang="{code}" href="{href}">')
    root = SITE + ('' if page == 'index.html' else page)
    lines.append(f'<link rel="alternate" hreflang="x-default" href="{root}">')
    return '\n'.join(lines)


def switcher(current: str, page: str, languages: list[str]) -> str:
    links = []
    for code in languages:
        href = ('../' if current != 'en' else '') + ('' if code == 'en' else f'{code}/') + page
        name = LANGUAGE_NAMES.get(code, code)
        if code == current:
            links.append(f'<span aria-current="true">{name}</span>')
        else:
            links.append(f'<a href="{href}" hreflang="{code}">{name}</a>')
    return ('<nav class="langs" data-nt aria-label="Language">'
            + ' · '.join(links) + '</nav>')


ALTERNATE = re.compile(r'[ \t]*<link rel="alternate"[^>]*>\n?')


def localise(markup: str, code: str, page: str, languages: list[str]) -> str:
    """Point a generated page at the root's assets and at its own siblings."""
    # The English page carries its own alternates, and the generated one is a
    # copy of it: without this they accumulate a set per build.
    markup = ALTERNATE.sub('', markup)
    markup = markup.replace('<html lang="en">', f'<html lang="{code}">', 1)
    markup = re.sub(r'(src|href)="(img/|style\.css|downloads/)', r'\1="../\2', markup)
    # The cover's own script loads its five plates by relative path. Left
    # alone, a page in /nl/ asks for /nl/img/cover_iron.webp, the images never
    # arrive, and the canvas waits for ever -- which is what an empty hero
    # with a perfectly translated masthead turned out to be.
    markup = re.sub(r"(['\"])img/", r"\1../img/", markup)
    markup = markup.replace('content="' + SITE, 'content="' + SITE + f'{code}/')
    # Images live once, at the root. The line above sent og:image to
    # /nl/img/og.jpg, which does not exist, so every translated page was
    # shared with no picture at all.
    markup = markup.replace(SITE + f'{code}/img/', SITE + 'img/')
    # The store badges and the share card exist in every language; the
    # English page names the -en file and each language takes its own.
    markup = re.sub(r'((?:img/(?:badges/appstore|badges/googleplay|share|qr/qr|print/poster|print/sticker))|'
                    r'(?:downloads/(?:poster|stickers|sticker)))-en\.', rf'\1-{code}.', markup)
    markup = markup.replace('href="' + SITE, 'href="' + SITE + f'{code}/')
    markup = markup.replace('</head>', alternates(page, languages) + '\n</head>', 1)
    markup = markup.replace('</footer>', switcher(code, page, languages) + '\n</footer>', 1)
    return markup


def build(codes: list[str]) -> None:
    languages = languages_built()
    for code in codes:
        strings = json.loads((STRINGS / f'{code}.json').read_text())
        missing = 0

        def translate(text: str) -> str:
            nonlocal missing
            if text in strings and strings[text]:
                return strings[text]
            missing += 1
            return text

        folder = ROOT / code
        folder.mkdir(exist_ok=True)
        for page in PAGES:
            parser = Extractor(translate=translate)
            parser.feed((ROOT / page).read_text())
            markup = localise(parser.result(), code, page, languages)
            before = DOM_LOOKUP.findall((ROOT / page).read_text())
            for english, translated in ((s, strings.get(s)) for s in SCRIPT_STRINGS):
                if not translated:
                    continue
                # ' · day ' is glued to a number by the script, and a
                # translator returns '· Tag' without the spaces it was given:
                # "Geglättet· Tag461". The padding belongs to the code, so it
                # is put back here rather than trusted to survive the trip.
                lead = english[:len(english) - len(english.lstrip())]
                trail = english[len(english.rstrip()):]
                markup = markup.replace(f"'{english}'", f"'{lead}{translated.strip()}{trail}'")
            after = DOM_LOOKUP.findall(markup)
            if before != after:
                changed = [(a[1], b[1]) for a, b in zip(before, after) if a != b]
                sys.exit(f'{code}/{page}: a translation renamed a DOM lookup: {changed}')
            (folder / page).write_text(markup)
        print(f'{code}: {len(PAGES)} pages' + (f', {missing} strings still English' if missing else ''))

    # The English pages get the alternates and the switcher too, or a reader
    # who lands on the root has no way to leave it.
    for page in PAGES:
        markup = ALTERNATE.sub('', (ROOT / page).read_text())
        markup = re.sub(r'[ \t]*<nav class="langs".*?</nav>\n?', '', markup, flags=re.S)
        markup = markup.replace('</head>', alternates(page, languages) + '\n</head>', 1)
        markup = markup.replace('</footer>', switcher('en', page, languages) + '\n</footer>', 1)
        (ROOT / page).write_text(markup)
    print(f'en: alternates and switcher added to the root pages')


def main() -> None:
    command = sys.argv[1] if len(sys.argv) > 1 else 'extract'
    if command == 'extract':
        STRINGS.mkdir(exist_ok=True)
        strings = extract()
        (STRINGS / 'en.json').write_text(json.dumps(strings, ensure_ascii=False, indent=1))
        words = sum(len(k.split()) for k in strings)
        print(f'{len(strings)} strings, {words} words -> strings/en.json')
        return
    if command == 'build':
        codes = sys.argv[2:] or [p.stem for p in STRINGS.glob('*.json') if p.stem != 'en']
        if not codes:
            sys.exit('nothing to build: strings/ has only en.json')
        build(sorted(codes))
        return
    sys.exit(f'unknown command: {command}')


if __name__ == '__main__':
    main()
