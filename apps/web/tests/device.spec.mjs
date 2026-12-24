import { test, expect } from '@playwright/test';

test.use({
  baseURL: process.env.WEB_ORIGIN || 'http://127.0.0.1:3210',
  serviceWorkers: 'block',
  launchOptions: { channel: process.env.BROWSER_CHANNEL || undefined },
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
  const form = page.locator('#llm');
  await expect(form.getByRole('heading')).toHaveText('Ringkasan dan tanya jawab');
  await expect(form.locator('optgroup option')).toHaveText([
    'OpenAI',
    'Groq',
    'Google Gemini',
    'Anthropic',
    'OpenRouter',
    'Ollama',
    'Server lain (OpenAI-compatible)',
  ]);
  await form.locator('select').selectOption('custom');
  await form.getByLabel('Alamat dasar API').fill('https://my-provider.example/v1');
  await form.getByLabel('Model', { exact: true }).fill('test-model');
  await form.getByLabel(/Kunci API/).fill('test-only-value');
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
  await expect(page.locator('#ai input[type=password]')).toHaveValue('');
});

test('a phone can configure audio and review the destination before sending a local file', async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.route('**/api/v1/**', (route) => route.fulfill({ status: 401, json: {} }));
  const calls = [];
  await page.route('https://audio.example/v1/**', (route) => {
    const headers = {
      'access-control-allow-origin': '*',
      'access-control-allow-headers': 'authorization, content-type',
      'access-control-allow-methods': 'POST,OPTIONS',
    };
    if (route.request().method() === 'OPTIONS') return route.fulfill({ status: 204, headers });
    calls.push(route.request());
    return route.fulfill({ headers, json: { text: 'Hasil transkripsi rapat.' } });
  });
  await page.goto('/app/private?start=file');
  await expect(page.locator('#start-file')).toBeVisible();
  await page
    .locator('#private-file')
    .setInputFiles({ name: 'Catatan.wav', mimeType: 'audio/wav', buffer: Buffer.from('fixture') });
  await page.getByRole('link', { name: 'pilih penyedia audio' }).click();
  const nav = page.locator('.mobile-prefs select');
  await nav.selectOption('cloud');
  await expect(page.getByRole('link', { name: 'Masuk ke Recaps' })).toBeVisible();
  await nav.selectOption('ai');
  const form = page.locator('.provider-editor').first();
  await form.locator('select').selectOption('custom');
  await form.getByLabel('Alamat dasar API').fill('https://audio.example/v1');
  await form.getByLabel('Model', { exact: true }).fill('test-transcription');
  await page.getByRole('link', { name: 'Kembali ke Mode Privat' }).click();
  const transcribe = page.getByRole('button', { name: 'Buat transkrip', exact: true });
  await transcribe.click();
  await expect(page.getByRole('dialog')).toContainText('audio.example');
  await page.getByRole('button', { name: 'Batal' }).click();
  expect(calls).toHaveLength(0);
  await transcribe.click();
  await page.getByRole('button', { name: 'Kirim dan proses' }).click();
  await expect(page.getByText('Hasil transkripsi rapat.')).toBeVisible();
  expect(calls.map((req) => req.url())).toEqual(['https://audio.example/v1/audio/transcriptions']);
});
test('missing local note offers a next step without hiding the rest of the workspace', async ({ page }) => {
  await page.route('**/api/v1/**', (route) => route.abort());
  await page.goto('/app/private?open=missing');
  await expect(page.locator('main').getByRole('alert')).toContainText('Coba buka di perangkat asal');
  await page.getByRole('button', { name: 'Mulai dengan teks' }).click();
  await expect(page.locator('#manual-segment')).toBeEditable();
  await expect(page.locator('main').getByRole('alert')).toHaveCount(0);
});
