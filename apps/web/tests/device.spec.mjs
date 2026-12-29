import { execFileSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { test, expect } from '@playwright/test';

test.use({
  baseURL: process.env.WEB_ORIGIN || 'http://127.0.0.1:3210',
  serviceWorkers: 'block',
  launchOptions: {
    channel: process.env.BROWSER_CHANNEL || undefined,
    args: process.env.RECAPS_SAMPLE_WAV
      ? [
          '--use-fake-device-for-media-stream',
          '--use-fake-ui-for-media-stream',
          '--use-file-for-fake-audio-capture=' + process.env.RECAPS_SAMPLE_WAV,
        ]
      : [],
  },
});
test.setTimeout(100000);

test('guest can work without the API, confirm one provider and keep keys out of storage', async ({
  page,
}) => {
  await page.route('**/api/v1/**', (route) => route.abort());
  const calls = [];
  await page.route('https://my-provider.example/v1/**', (route) => {
    const req = route.request();
    const headers = {
      'access-control-allow-origin': '*',
      'access-control-allow-headers': 'authorization,content-type',
      'access-control-allow-methods': 'OPTIONS,POST,GET',
    };
    if (req.method() === 'OPTIONS') return route.fulfill({ status: 204, headers });
    if (req.url().endsWith('/models')) {
      return route.fulfill({ headers, json: { data: [{ id: 'test-model' }, { id: 'whisper-1' }] } });
    }
    calls.push(req);
    return route.fulfill({
      headers,
      json: {
        choices: [
          {
            message: {
              content: calls.length === 1 ? 'Poin rapat tersimpan.' : 'Rapat membahas pesanan pelanggan.',
            },
          },
        ],
      },
    });
  });
  await page.goto('/app');
  await expect(page.locator('.meeting-action')).toHaveCount(3);
  await page.getByText('Mulai dengan teks', { exact: true }).click();
  await page.locator('#manual-segment').fill('Rapat membahas pesanan.');
  await page.getByRole('button', { name: 'Tambah segmen' }).click();
  await expect(page.getByText(/1 segmen/).first()).toBeVisible();
  await page.getByRole('link', { name: 'AI & salinan', exact: true }).click();
  await page.getByRole('button', { name: /Ringkasan & tanya jawab/ }).click();
  const form = page.locator('#llm');
  await expect(form.getByRole('heading')).toHaveText('Ringkasan dan tanya jawab');
  await expect(form.getByRole('combobox', { name: 'Ringkasan dan tanya jawab' }).locator('optgroup option')).toHaveText([
    'OpenAI',
    'Groq',
    'Google Gemini',
    'Anthropic',
    'OpenRouter',
    'Ollama',
    'Server lain (OpenAI-compatible)',
  ]);
  await form.getByRole('combobox', { name: 'Ringkasan dan tanya jawab' }).selectOption('custom');
  await form.getByLabel('Alamat dasar API').fill('https://my-provider.example/v1');
  await form.getByLabel(/Kunci API/).fill('test-only-value');
  await form.getByRole('button', { name: 'Muat daftar model' }).click();
  await expect(form.getByRole('combobox', { name: 'Model', exact: true }).locator('option')).toHaveText([
    'Muat daftar model dari penyedia', 'test-model',
  ]);
  await form.getByRole('combobox', { name: 'Model', exact: true }).selectOption('test-model');
  await page.getByRole('link', { name: 'Kembali ke Mode Privat' }).click();
  await page.getByRole('button', { name: 'Buat ringkasan', exact: true }).click();
  await expect(page.getByRole('dialog')).toContainText('my-provider.example');
  expect(calls).toHaveLength(0);
  await page.getByRole('button', { name: 'Kirim dan proses' }).click();
  await expect(page.getByText('Poin rapat tersimpan.')).toBeVisible();
  expect(calls).toHaveLength(1);
  expect(calls[0].postDataJSON().model).toBe('test-model');
  expect(calls[0].headers().authorization).toBe('Bearer test-only-value');
  await page.getByLabel('Pertanyaan', { exact: true }).fill('Apa pesanan yang dibahas?');
  await page.getByRole('button', { name: 'Tanya', exact: true }).click();
  await expect(page.getByRole('dialog')).toContainText('Rapat membahas pesanan.');
  expect(calls).toHaveLength(1);
  await page.getByRole('button', { name: 'Kirim dan proses' }).click();
  await expect(page.getByText('Rapat membahas pesanan pelanggan.')).toBeVisible();
  expect(calls[1].postDataJSON().messages.at(-1).content).toContain('Apa pesanan yang dibahas?');
  expect(calls[1].url()).toBe('https://my-provider.example/v1/chat/completions');
  expect(await page.evaluate(() => JSON.stringify([localStorage, sessionStorage]))).not.toContain(
    'test-only-value',
  );
  await page.goto('/app');
  await page.locator('.records a').first().click();
  await expect(page.getByText('Poin rapat tersimpan.')).toBeVisible();
  await page.getByRole('link', { name: 'AI & salinan', exact: true }).click();
  await page.getByRole('button', { name: /Ringkasan & tanya jawab/ }).click();
  await expect(page.locator('#ai input[type=password]')).toHaveValue('');
});

test('a guest sees the local transcribe action as soon as an audio file is saved', async ({ page }) => {
  await page.route('**/api/v1/**', (route) => route.abort());
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/app/private?start=file');
  await page.locator('#private-file').setInputFiles({
    name: 'sample.wav', mimeType: 'audio/wav', buffer: Buffer.from('WAV fixture'),
  });
  await expect(page.getByText('Rekaman tersimpan.', { exact: true })).toBeVisible();
  await expect(page.getByRole('combobox', { name: 'Bahasa rekaman' })).toBeVisible();
  const audio = await page.locator('#private-audio').boundingBox();
  const picker = await page.locator('#start-file').boundingBox();
  expect(audio.y).toBeLessThan(picker.y);
  expect(await page.locator('.device-room').innerText()).not.toMatch(/[â€¢Â·â€”]/);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await expect(page.getByRole('button', { name: 'Unduh model Whisper (56 MB)' })).toBeEnabled();
  const size = page.getByLabel('Model transkripsi');
  await expect(size).toHaveValue('tiny');
  const requests = [];
  page.on('request', r => {
    if (r.url().includes('/whisper-base/')) requests.push(r.url());
  });
  await size.selectOption('base');
  await expect(page.getByRole('button', { name: /Unduh Whisper Base/ })).toBeEnabled();
  expect(requests).toEqual([]);
  await expect(page).toHaveURL(/\/app\/private\?open=/);
  await page.evaluate(async () => {
    const id = new URLSearchParams(location.search).get('open');
    const db = await new Promise((resolve, reject) => {
      const request = indexedDB.open('recaps-private');
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(request.error);
    });
    await new Promise((resolve, reject) => {
      const transaction = db.transaction('sessions', 'readwrite');
      const store = transaction.objectStore('sessions');
      const request = store.get(id);
      request.onsuccess = () => store.put({
        ...request.result,
        localTranscription: { id: 'interrupted-fixture', language: 'id-en', state: 'running' },
      });
      transaction.oncomplete = resolve;
      transaction.onerror = () => reject(transaction.error);
    });
    db.close();
  });
  await page.reload();
  await expect(page.getByText('Transkripsi terputus. Rekaman tersimpan.')).toBeVisible();
  await expect(size).toHaveValue('tiny'); // A prior checkpoint without a size belongs to Tiny.
  await expect(page.getByLabel('Bahasa rekaman')).toHaveValue('id-en');
  await expect(page.getByRole('button', { name: 'Unduh model Whisper (56 MB)' })).toBeEnabled();
});

test('a phone exposes local transcription and no second provider key', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.route('**/api/v1/**', (route) => route.fulfill({ status: 401, json: {} }));
  await page.goto('/app/settings?tab=ai#audio');
  const audio = page.locator('#audio');
  await expect(audio.locator('option')).toHaveCount(2);
  await expect(audio.locator('input[type=password]')).toHaveCount(0);
  await audio.locator('select').selectOption('whisper');
  await expect(audio.getByRole('button', { name: /Unduh model/ })).toBeVisible();
  await page.locator('.mobile-prefs select').selectOption('cloud');
  await expect(page.getByRole('link', { name: 'Masuk ke Recaps' })).toBeVisible();
});

test('missing local note offers a next step without hiding the rest of the workspace', async ({ page }) => {
  await page.route('**/api/v1/**', (route) => route.abort());
  await page.goto('/app/private?open=missing');
  await expect(page.locator('main').getByRole('alert')).toContainText('Coba buka di perangkat asal');
  await page.getByRole('button', { name: 'Mulai dengan teks' }).click();
  await expect(page.locator('#manual-segment')).toBeEditable();
  await expect(page.locator('main').getByRole('alert')).toHaveCount(0);
});

test('Whisper downloads only on request and handles unavailable files without switching providers', async ({
  page,
}) => {
  const attempts = [];
  await page.route('**/whisper-core/**', (r) => {
    attempts.push(r.request().url());
    return r.abort();
  });
  await page.goto('/app/settings?tab=ai');
  await page.locator('#audio select').selectOption('whisper');
  await expect(page.getByText(/disarankan memakai laptop/)).toBeVisible();
  expect(attempts).toHaveLength(0);
  await page.getByRole('button', { name: /Unduh model/ }).click();
  await expect(page.getByText(/Model belum siap/)).toBeVisible();
  expect(attempts.length).toBeGreaterThan(0);
  await expect(page.locator('#audio select')).toHaveValue('whisper');
});

if (process.env.RECAPS_SAMPLE_WAV && process.env.CHECK_LOCAL_WHISPER === '1') {
  test.describe('mobile Base', () => {
    test.use({ hasTouch: true });
    test('download Whisper, transcribe an MP3 with Base offline on a touch viewport', async ({ page, context }) => {
      test.setTimeout(270000);
      const audio = join(dirname(process.env.RECAPS_SAMPLE_WAV), 'base-test.mp3');
      execFileSync('ffmpeg', ['-y', '-loglevel', 'error', '-i', process.env.RECAPS_SAMPLE_WAV,
        '-ar', '24000', '-ac', '1', '-b:a', '128k', audio]);
      await page.setViewportSize({ width: 390, height: 844 });
      await page.goto('/app/private?start=file');
      await page.locator('#private-file').setInputFiles(audio);
      await expect(page.getByText('Rekaman tersimpan.', { exact: true })).toBeVisible();
      await page.getByLabel('Model transkripsi').selectOption('base');
      await page.getByRole('button', { name: /Unduh Whisper Base/ }).click();
      const run = page.getByRole('button', { name: 'Transkripsi di perangkat' });
      await expect(run).toBeEnabled({ timeout: 150000 });
      const posts = [];
      page.on('request', (r) => { if (r.method() === 'POST') posts.push(r.url()); });
      await context.setOffline(true);
      await run.click();
      const outcome = page.getByText(/Transkrip tersimpan|gagal|tidak cukup|rusak|terhenti|tidak terbaca/i).first();
      await expect(outcome).toContainText(/Transkrip tersimpan/, { timeout: 95000 });
      await expect(page.getByRole('list', { name: 'Segmen transkrip' })).toContainText(/proposal.*friday/i);
      await expect(page.getByLabel('Model transkripsi')).toHaveValue('base');
      expect(posts).toEqual([]);
    });
  });

  test('download Whisper, transcribe offline and remove the local model', async ({ page, context }) => {
    test.setTimeout(300000);
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto('/app/settings?tab=ai');
    await page.locator('#audio select').selectOption('whisper');
    const download = page.getByRole('button', { name: /Unduh model/ });
    await download.click();
    await page.getByRole('button', { name: 'Batalkan', exact: true }).click();
    await download.click();
    await expect(page.getByText('Siap digunakan offline')).toBeVisible({ timeout: 160000 });
    // Existing installs keep their weights and only need the new CPU runtime.
    await page.evaluate(async () => {
      const name = (await caches.keys()).find((key) => key.startsWith('whisper-local-'));
      const cache = await caches.open(name);
      for (const key of await cache.keys()) {
        if (key.url.includes('/ort-wasm-') || key.url.includes('/whisper-worker.mjs')) await cache.delete(key);
      }
    });
    const modelRequests = [];
    page.on('request', (r) => {
      if (r.url().includes('huggingface.co/')) modelRequests.push(r.url());
    });
    await page.reload();
    await page.getByRole('button', { name: /Perbarui Whisper/ }).click();
    await expect(page.getByText('Siap digunakan offline')).toBeVisible({ timeout: 45000 });
    expect(modelRequests).toEqual([]);
    await page.getByRole('link', { name: 'Kembali ke Mode Privat' }).click();
    await page.getByRole('button', { name: 'File', exact: true }).click();
    await page.locator('#private-file').setInputFiles(process.env.RECAPS_SAMPLE_WAV);
    await page.getByLabel('Bahasa rekaman').selectOption('english');
    const uploads = [];
    page.on('request', (r) => {
      if (r.method() === 'POST') uploads.push(r.url());
    });
    await context.setOffline(true);
    const run = page.getByRole('button', { name: 'Transkripsi di perangkat' });
    await run.click();
    await page.getByRole('button', { name: 'Batalkan transkripsi' }).click();
    await expect(page.getByText(/Transkripsi dibatalkan/)).toBeVisible();
    await run.click();
    await expect(page.getByText(/proposal.*Friday/i).first()).toBeVisible({ timeout: 90000 });
    await expect(page.getByText(/Transkrip tersimpan/)).toBeVisible();
    const originalNote = page.url();
    await page.getByRole('button', { name: 'Transkripsi di salinan baru' }).click();
    await expect(page.getByText(/Transkrip tersimpan/)).toBeVisible({ timeout: 90000 });
    expect(page.url()).not.toEqual(originalNote);
    await expect(page.getByRole('list', { name: 'Segmen transkrip' })).toContainText(/proposal.*Friday/i);
    const mixed = process.env.RECAPS_BROWSER_LAB && join(dirname(process.env.RECAPS_SAMPLE_WAV), 'mixed.wav');
    if (mixed && existsSync(mixed)) {
      const mp3 = join(dirname(mixed), 'private-mixed.mp3');
      execFileSync('ffmpeg', ['-y', '-loglevel', 'error', '-i', mixed, '-ar', '24000', '-ac', '1', '-b:a', '128k', mp3]);
      await page.locator('#private-file').setInputFiles(mp3);
      await expect(page.getByText('Rekaman tersimpan.', { exact: true })).toBeVisible();
      let workers = 0;
      page.on('worker', (worker) => { if (worker.url().startsWith('blob:')) workers++; });
      await page.getByLabel('Bahasa rekaman').selectOption('id-en');
      await run.click();
      await expect(page.getByRole('list', { name: 'Segmen transkrip' })).toBeVisible({ timeout: 90000 });
      await expect(page.getByText('Transkripsi 0%', { exact: true })).toHaveCount(0);
      await expect(page.getByRole('button', { name: 'Lanjutkan transkripsi' })).toHaveCount(0);
      await context.setOffline(false);
      await page.reload();
      await expect(page.getByText('Transkrip tersimpan.', { exact: false })).toBeVisible({ timeout: 90000 });
      expect(workers).toBe(2); // One model load per page, even with multiple speech windows.
      await expect(page.getByText('Belum ada segmen', { exact: false })).toHaveCount(0);
      const transcript = page.getByRole('list', { name: 'Segmen transkrip' });
      await expect(transcript).toContainText(/proposal|friday|budget|million|server|twenty/i);
      await expect(transcript).toContainText(/budi|laporan|jumat|desember/i);
      await expect(transcript.getByText('Bahasa Indonesia').first()).toBeVisible();
      await expect(transcript.getByText('Bahasa Inggris').first()).toBeVisible();
      await expect(page).toHaveURL(/\/app\/private\?open=/);
      await page.reload();
      await expect(page.getByLabel('Bahasa rekaman')).toHaveValue('id-en');
      await expect(transcript).toContainText(/budi|laporan|jumat|desember/i);
      await expect(transcript.getByText('Bahasa Indonesia').first()).toBeVisible();
      await expect(transcript.getByText('Bahasa Inggris').first()).toBeVisible();
      await context.setOffline(true);
    }
    const silence = Buffer.alloc(44 + 32000);
    silence.write('RIFF', 0); silence.writeUInt32LE(silence.length - 8, 4);
    silence.write('WAVEfmt ', 8); silence.writeUInt32LE(16, 16);
    silence.writeUInt16LE(1, 20); silence.writeUInt16LE(1, 22);
    silence.writeUInt32LE(16000, 24); silence.writeUInt32LE(32000, 28);
    silence.writeUInt16LE(2, 32); silence.writeUInt16LE(16, 34);
    silence.write('data', 36); silence.writeUInt32LE(32000, 40);
    await page.locator('#private-file').setInputFiles({
      name: 'silence.wav', mimeType: 'audio/wav', buffer: silence,
    });
    await expect(page.getByText('Rekaman tersimpan.', { exact: true })).toBeVisible();
    await run.click();
    await expect(page.getByText(/Tidak ada suara yang terbaca/)).toBeVisible();
    await expect(page.getByText(/Transkrip tersimpan/)).toHaveCount(0);
    // Use the same fixture as a browser microphone, then process the completed WebM offline.
    await page.getByRole('button', { name: 'Rekam', exact: true }).click();
    await page.locator('#private-title').fill('Rekam offline');
    await page.getByLabel(/Semua peserta/).check();
    await page.locator('#start-record').click();
    await expect(page.getByText('Merekam', { exact: true })).toBeVisible();
    await expect(page.locator('.capture-bar time')).toContainText(/0:0[89]|0:1[0-9]/, { timeout: 21000 });
    await page.getByRole('button', { name: 'Selesai', exact: true }).click();
    await expect(page.getByText(/proposal.*Friday/i)).toHaveCount(0);
    // This recording uses the English-only microphone fixture.
    await page.getByLabel('Bahasa rekaman').selectOption('english');
    await run.click();
    await expect(page.getByText(/proposal.*Friday/i).first()).toBeVisible({ timeout: 90000 });
    await page.locator('#private-question').fill('proposal Friday');
    await page.getByRole('button', { name: 'Tanya', exact: true }).click();
    await expect(page.getByText('Dari transkrip di perangkat ini:')).toBeVisible();
    await expect(page.locator('[aria-live="polite"] li').filter({ hasText: /proposal/i }).first()).toBeVisible();
    await page.getByRole('button', { name: 'Hapus semua data lokal', exact: true }).click();
    await page.locator('dialog[open]').getByRole('button', { name: 'Hapus semua data lokal' }).click();
    await expect(page.getByText('Semua data privat di perangkat ini sudah dihapus.')).toBeVisible();
    await expect(page.locator('button[aria-label^="Hapus sesi "]')).toHaveCount(0);
    expect(uploads).toEqual([]);
    await context.setOffline(false);
    await page.getByRole('link', { name: 'AI & salinan', exact: true }).click();
    await page.getByRole('button', { name: 'Hapus model' }).click();
    await expect(download).toBeVisible();
    expect(
      await page.evaluate(async () => (await caches.keys()).some((k) => k.startsWith('whisper-local-'))),
    ).toBe(false);
  });
}

