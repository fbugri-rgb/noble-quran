#!/usr/bin/env node
// Renders img/share-<lang>.jpg from share.html, one per language.
//
//   node tool/share_cards.mjs
//
// Rendered at 2x and scaled down, and saved as a JPEG under 300 KB: WhatsApp
// quietly drops a preview image larger than that, which is the whole point
// of the card.

import { execFileSync } from 'node:child_process';
import { statSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from '/Users/homelab/.local/share/media-tools/node_modules/playwright-core/index.mjs';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const langs = ['en', 'nl', 'fr', 'de', 'es', 'it', 'tr', 'id', 'ru'];

const browser = await chromium.launch({ channel: 'chrome' });
const page = await browser.newPage({ viewport: { width: 1200, height: 630 }, deviceScaleFactor: 2 });
for (const lang of langs) {
  await page.goto(`file://${join(root, 'share.html')}?lang=${lang}`);
  await page.evaluate(() => document.fonts.ready);
  await page.waitForFunction(() => [...document.images].every((i) => i.complete && i.naturalWidth > 0));
  const raw = join(root, `img/share-${lang}.png`);
  await page.screenshot({ path: raw });
  const out = join(root, `img/share-${lang}.jpg`);
  execFileSync('ffmpeg', ['-loglevel', 'error', '-y', '-i', raw, '-vf', 'scale=1200:630:flags=lanczos', '-q:v', '3', out]);
  execFileSync('rm', [raw]);
  const kb = Math.round(statSync(out).size / 1024);
  if (kb > 300) throw new Error(`${out} is ${kb} KB; WhatsApp drops previews over 300 KB`);
  console.log(`${out} ${kb} KB`);
}
await browser.close();
