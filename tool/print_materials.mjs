#!/usr/bin/env node
// Renders the printable materials from print/materials.html, every language.
//
//   python3 tool/qr.py && python3 tool/print_data.py   # first, if either changed
//   node tool/print_materials.mjs
//
// downloads/poster-<lang>.pdf    A4 poster for a notice board, vector
// downloads/stickers-<lang>.pdf  A4 sheet of six 80 mm round stickers
// downloads/sticker-<lang>.png   one sticker at 1890 px (600 dpi), for a print shop
//
// Every QR code is decoded again from the rendered sticker image, so a design
// change that makes a code unreadable stops the build instead of reaching a wall.

import { execFileSync } from 'node:child_process';
import { mkdirSync, readFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from '/Users/homelab/.local/share/media-tools/node_modules/playwright-core/index.mjs';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const data = readFileSync(join(root, 'print/data.json'), 'utf8');
const langs = ['en', 'nl', 'fr', 'de', 'es', 'it', 'tr', 'id', 'ru'];
const out = join(root, 'downloads');
mkdirSync(out, { recursive: true });
mkdirSync(join(root, 'img/print'), { recursive: true });

const browser = await chromium.launch({ channel: 'chrome' });
async function open(kind, lang, options = {}) {
  const page = await browser.newPage(options);
  await page.addInitScript(`window.DATA = ${data};`);
  await page.goto(`file://${join(root, 'print/materials.html')}?kind=${kind}&lang=${lang}`);
  await page.evaluate(() => document.fonts.ready);
  await page.waitForFunction(() => [...document.images].filter((i) => i.offsetParent).every((i) => i.complete && i.naturalWidth > 0));
  return page;
}

for (const lang of langs) {
  for (const kind of ['poster', 'stickers']) {
    const page = await open(kind, lang);
    if (kind === 'poster') {
      // The longest language decides the layout: nothing may cross the inner
      // gold frame (9 mm in from the edge).
      const over = await page.evaluate(() => {
        const mm = 96 / 25.4, limit = 297 * mm - 10 * mm;
        const foot = document.querySelector('.p-foot').getBoundingClientRect();
        return foot.bottom > limit ? Math.round((foot.bottom - limit) / mm * 10) / 10 : 0;
      });
      if (over) throw new Error(`poster-${lang}: the footer runs ${over} mm past the frame`);
    }
    await page.pdf({ path: join(out, `${kind}-${lang}.pdf`), format: 'A4', printBackground: true, preferCSSPageSize: true });
    if (kind === 'poster') {
      // A small preview for the website's download page.
      await page.setViewportSize({ width: 794, height: 1123 });
      const raw = join(root, `img/print/poster-${lang}.png`);
      await page.screenshot({ path: raw });
      execFileSync('ffmpeg', ['-loglevel', 'error', '-y', '-i', raw, '-vf', 'scale=420:-1:flags=lanczos', '-q:v', '4',
        join(root, `img/print/poster-${lang}.jpg`)]);
      execFileSync('rm', [raw]);
    }
    await page.close();
  }
  // 80 mm at 600 dpi is 1890 px; the page is laid out in mm, so scale to it.
  const page = await open('sticker', lang, { viewport: { width: 303, height: 303 }, deviceScaleFactor: 1890 / 302.4 });
  const png = join(out, `sticker-${lang}.png`);
  await (await page.$('.sticker')).screenshot({ path: png, omitBackground: true });
  await page.close();
  execFileSync('ffmpeg', ['-loglevel', 'error', '-y', '-i', png, '-vf', 'scale=320:-1:flags=lanczos',
    join(root, `img/print/sticker-${lang}.png`)]);
  const read = execFileSync('python3', ['-c',
    'import cv2,sys; print(cv2.QRCodeDetector().detectAndDecode(cv2.imread(sys.argv[1]))[0])', png]).toString().trim();
  const want = `https://fbugri-rgb.github.io/noble-quran/${lang === 'en' ? '' : lang + '/'}app.html`;
  if (read !== want) throw new Error(`${png}: the code reads ${JSON.stringify(read)}, not ${want}`);
  console.log(`${lang}: poster, stickers, sticker (QR reads back)`);
}
await browser.close();
