import { test, expect } from '@playwright/test';
import { randomUUID } from 'node:crypto';
import { execFileSync } from 'node:child_process';
import { readFileSync, statSync } from 'node:fs';

const lab = process.env.RECAPS_BROWSER_LAB;
const origin = 'http://127.0.0.1:3210';
const api = 'http://127.0.0.1:8000/api/v1';
const email = 'browser@example.invalid';
const fixture = (mode) => execFileSync('../api/.venv/bin/python', ['../api/qa_browser.py', mode]);
test.use({
  baseURL: origin, serviceWorkers: 'block',
  launchOptions: { channel: process.env.BROWSER_CHANNEL || undefined, args: [
    '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream',
    '--use-file-for-fake-audio-capture=' + lab + '/short.wav',
  ] },
});
test.setTimeout(210000);

test('disposable SMTP inbox and Groq transport with real browser and API', async ({ page, context, browser }) => {
  test.skip(!lab, 'Requires isolated browser lab');
  page.setDefaultTimeout(12000);
  const button = (name) => page.getByRole('button', { name, exact: true });
  const options = async () => (await (await page.request.get(api + '/auth/options')).json());
  const usage = async (p = page) => await (await p.request.get(api + '/usage')).json();
  const password = randomUUID();
  const changed = randomUUID();
  async function credentials(value) {
    await page.locator('#email').fill(email);
    await page.locator('#password').fill(value);
  }
  async function signup() {
    await page.goto('/register');
    await expect(page.getByText('Sisa 20 dari 20 kursi')).toBeVisible();
    await credentials(password);
    await page.getByRole('checkbox').check();
    await button('Buat akun').click();
    await expect(page.getByRole('heading', { name: 'Cek email verifikasi' })).toBeVisible();
    await page.reload();
    await expect(page.getByRole('heading', { name: 'Cek email verifikasi' })).toBeVisible();
    expect((await options()).registration_remaining).toBe(19);
    expect((await context.cookies()).some((c) => c.name === 'recaps_preview_session')).toBe(false);
  }
  async function login(value, status = 200) {
    await page.goto('/login');
    await credentials(value);
    const response = page.waitForResponse((r) => r.url().endsWith('/auth/login') && r.request().method() === 'POST');
    await button('Masuk').click();
    expect((await response).status()).toBe(status);
    if (status === 200) await expect(page).toHaveURL(origin + '/app');
  }
  async function logout() {
    await page.goto('/app/settings');
    await button('Keluar').click();
    await expect(page).toHaveURL(origin + '/');
  }
  async function ask(question, text) {
    const box = page.getByLabel('Pertanyaan', { exact: true });
    await box.fill(question);
    await box.press('Enter');
    await expect(page.locator('.answers article').last()).toContainText(text, { timeout: 12000 });
  }
  async function inbox(kind) {
    const link = new URL(readFileSync(lab + '/' + kind, 'utf8'));
    expect(link.origin).toBe(origin);
    await page.goto(link.href);
    return link.searchParams.get(kind === 'verify' ? 'token' : 'reset_token');
  }
  const replay = async (path, token) => {
    const resp = await page.request.post(api + '/auth/' + path, {
      headers: { Origin: origin }, data: { token, password: randomUUID() },
    });
    expect(resp.status()).toBe(400);
  };
  await test.step('reservation, expiry, verification and reset', async () => {
    const config = await options();
    expect(config.billing_live).toBe(false);
    expect(config.plans.free).toMatchObject({ minutes_per_month: 300, max_meeting_minutes: 90, asks_per_day: 50 });
    await page.goto('/pricing');
    await expect(page.getByText('300 menit sekali setelah verifikasi')).toBeVisible();
    await expect(page.getByText('50 permintaan AI Recaps sekali')).toBeVisible();
    await expect(page.getByText('1.500 menit transkripsi per bulan')).toBeVisible();
    await expect(page.getByText(/Kedua paket mendukung kunci sendiri/)).toBeVisible();
    await signup();
    for (const path of ['/register', '/login', '/onboarding', '/app']) {
      await page.goto(path);
      await expect(page).toHaveURL(origin + '/verify-email');
      await expect(page.getByRole('heading', { name: 'Cek email verifikasi' })).toBeVisible();
    }
    const firstLink = new URL(readFileSync(lab + '/verify', 'utf8'));
    await button('Kirim ulang tautan').click();
    await expect(page.getByText(/Tautan baru dikirim/)).toBeVisible();
    const secondLink = new URL(readFileSync(lab + '/verify', 'utf8'));
    expect(secondLink.searchParams.get('token')).not.toBe(firstLink.searchParams.get('token'));
    await replay('verify-email', firstLink.searchParams.get('token'));
    fixture('expire');
    await page.reload();
    await expect(page.getByRole('heading', { name: 'Cek email verifikasi' })).toBeVisible();
    expect((await options()).registration_remaining).toBe(20);
    await button('Perbarui reservasi').click();
    await page.locator('#wait-email').fill(email);
    await page.locator('#wait-password').fill(password);
    await page.getByRole('checkbox').check();
    await button('Perbarui reservasi dan kirim email').click();
    await expect(page.getByText(/Tautan baru dikirim/)).toBeVisible();
    await expect(page).toHaveURL(origin + '/verify-email');
    const freshLink = new URL(readFileSync(lab + '/verify', 'utf8'));
    const other = await browser.newContext();
    const mail = await other.newPage();
    await mail.goto(freshLink.href);
    await expect(mail.getByText(/Email kamu terverifikasi/)).toBeVisible();
    await other.close();
    const token = freshLink.searchParams.get('token');
    await page.reload();
    await expect(page.getByText(/Email kamu terverifikasi/)).toBeVisible();
    await replay('verify-email', token);
    expect((await options()).registration_remaining).toBe(19);
    await login(password);
    await logout();
    await page.goto('/verify-email');
    await expect(page.getByRole('heading', { name: 'Tautan verifikasi diperlukan' })).toBeVisible();
    await page.goto('/login');
    await button('Lupa kata sandi?').click();
    await page.locator('#email').fill(email);
    await button('Kirim tautan reset').click();
    await expect(page.getByText(/Kalau email itu terdaftar/)).toBeVisible();
    const reset = await inbox('reset');
    await page.locator('#password').fill(changed);
    await button('Simpan kata sandi baru').click();
    await expect(page).toHaveURL(origin + '/login');
    await replay('reset-password', reset);
    await login(password, 401);
    await login(changed);
  });
  await test.step('verification status and remote session revocation', async () => {
    const context = await browser.newContext({
      userAgent: 'Mozilla/5.0 (iPhone) Version/18.0 Safari/604.1',
    });
    const second = await context.newPage();
    try {
      await second.goto(origin + '/verify-email');
      await expect(second.getByRole('heading', { name: 'Tautan verifikasi diperlukan' })).toBeVisible();
      await second.goto(origin + '/login');
      await second.locator('#email').fill(email);
      await second.locator('#password').fill(changed);
      await second.getByRole('button', { name: 'Masuk', exact: true }).click();
      await expect(second).toHaveURL(origin + '/app');
      await second.goto(origin + '/verify-email');
      await expect(second.getByRole('heading', { name: 'Akun sudah terverifikasi' })).toBeVisible();

      await page.goto('/app/settings?tab=account');
      const sessions = page.getByRole('region', { name: 'Sesi masuk' });
      await expect(sessions.getByText('Browser ini')).toBeVisible();
      await expect(sessions.getByText('Safari di iPhone', { exact: true })).toBeVisible();
      await sessions.getByRole('button', { name: 'Keluarkan semua sesi lain', exact: true }).click();
      await page.getByRole('dialog').getByRole('button', { name: 'Keluarkan semua sesi lain', exact: true }).click();
      await expect(sessions.getByText('Sesi lain', { exact: true })).toHaveCount(0);
      expect((await second.request.get(api + '/me')).status()).toBe(401);
      expect((await page.request.get(api + '/me')).status()).toBe(200);
    } finally {
      await context.close();
    }
  });
  const key = 'gsk_' + randomUUID() + '4321';
  await test.step('Groq settings persist across login', async () => {
    await page.goto('/app/settings?tab=ai#llm');
    await expect(page.locator('input[type=password]')).toHaveCount(1);
    await expect(page.getByLabel('Kunci API Groq')).toBeVisible();
    await page.locator('#text-provider').selectOption('openai');
    await expect(page.getByLabel('Kunci API OpenAI')).toBeVisible();
    await page.locator('#text-provider').selectOption('groq');
    await expect(page.locator('#text-model')).toBeDisabled();
    await expect(page.locator('#text-storage')).toHaveValue('browser');
    await expect(button('Simpan')).toBeDisabled();
    await page.locator('#text-key').fill(key);
    await expect(page.locator('#text-model option')).toHaveText([
      'Pilih model', 'allam-2-7b', 'openai/gpt-oss-120b', 'openai/gpt-oss-20b', 'qwen/qwen3.8-27b',
    ]);
    await page.locator('#text-model').selectOption('openai/gpt-oss-20b');
    await button('Simpan').click();
    await expect(page.getByText(/kunci browser.+Penyedia melaporkan model openai\/gpt-oss-20b/)).toBeVisible();
    const connected = page.getByText(/Groq terhubung.*4321/);
    await expect(connected).toBeVisible();
    // A second browser knows the account preference, but has no local secret.
    const fresh = await browser.newContext({ storageState: await context.storageState() });
    try {
      const other = await fresh.newPage();
      let sent = 0;
      other.on('request', (r) => { if (r.url().includes('/device/assist')) sent++; });
      await other.goto(origin + '/app/private');
      await expect(other.getByText(/Kunci tidak tersedia di browser ini/)).toBeVisible();
      await expect(other.getByText('Groq openai/gpt-oss-20b', { exact: true })).toHaveCount(0);
      await other.getByText('Mulai dengan teks', { exact: true }).click();
      await other.locator('#manual-segment').fill('Budi akan menyiapkan dokumen.');
      await other.getByRole('button', { name: 'Tambah segmen' }).click();
      await other.getByRole('button', { name: 'Atur kunci untuk ringkasan' }).click();
      await expect(other.getByText(/Kunci Groq tidak tersedia/)).toBeVisible();
      await expect(other.getByText(/Groq terhubung|4321/)).toHaveCount(0);
      await expect(other.locator('#text-key')).toHaveCount(1);
      expect(sent).toBe(0);
    } finally {
      await fresh.close();
    }
    // Legacy encrypted browser records did not store provider/model metadata.
    await page.evaluate(async (uid) => new Promise((resolve, reject) => {
      const request = indexedDB.open('recaps-account-ai');
      request.onerror = () => reject(request.error);
      request.onsuccess = () => {
        const db = request.result;
        const transaction = db.transaction('connections', 'readwrite');
        const store = transaction.objectStore('connections');
        const read = store.get(uid);
        read.onsuccess = () => {
          const record = read.result;
          delete record.connection;
          store.put(record, uid);
        };
        transaction.oncomplete = () => { db.close(); resolve(); };
        transaction.onerror = () => { db.close(); reject(transaction.error); };
      };
    }), (await (await page.request.get(api + '/me')).json()).user.id);
    await page.reload();
    await expect(connected).toBeVisible();
    await logout();
    await login(changed);
    await page.goto('/app/settings?tab=ai#llm');
    await expect(connected).toBeVisible();
    await expect(page.locator('#text-key')).toHaveValue('');
    await expect(page.locator('#text-model option')).toHaveText([
      'Pilih model', 'allam-2-7b', 'openai/gpt-oss-120b', 'openai/gpt-oss-20b', 'qwen/qwen3.8-27b',
    ]);
    await page.locator('#text-model').selectOption('qwen/qwen3.8-27b');
    await expect(button('Simpan')).toBeEnabled();
    await button('Simpan').click();
    await expect(connected).toContainText('qwen/qwen3.8-27b');
    await page.locator('#text-model').selectOption('openai/gpt-oss-20b');
    await button('Simpan').click();
    await expect(connected).toContainText('openai/gpt-oss-20b');
    await button('Tes koneksi').click();
    await expect(page.getByText(/Tes koneksi berhasil.*kunci browser/)).toBeVisible();
    await page.goto('/app');
    await expect(page.getByText('Groq openai/gpt-oss-20b')).toBeVisible();
    await page.goto('/app/private');
    await expect(page.getByText('Groq openai/gpt-oss-20b', { exact: true })).toBeVisible();
    await page.goto('/status');
    await expect(page.getByText('Groq · openai/gpt-oss-20b', { exact: true })).toBeVisible();
    await expect(page.getByText('Tes terakhir berhasil', { exact: true })).toBeVisible();
    await page.goto('/app/settings?tab=ai#llm');
    fixture('provider-failure');
    await button('Tes koneksi').click();
    await expect(page.getByText(/Tes koneksi gagal.*503/)).toBeVisible();
    await button('Tes koneksi').click();
    await expect(page.getByText(/Tes koneksi berhasil.*kunci browser/)).toBeVisible();
    await expect(connected).toBeVisible();
    const stored = await page.evaluate(async (uid) => new Promise((resolve, reject) => {
      const req = indexedDB.open('recaps-account-ai');
      req.onerror = reject;
      req.onsuccess = () => {
        const read = req.result.transaction('connections').objectStore('connections').get(uid);
        read.onerror = reject;
        read.onsuccess = () => {
          resolve({ extractable: read.result.key.extractable, bytes: read.result.cipher.byteLength });
          req.result.close();
        };
      };
    }), (await (await page.request.get(api + '/me')).json()).user.id);
    expect(stored).toEqual({ extractable: false, bytes: key.length + 16 });
    expect(await page.evaluate((k) => JSON.stringify([sessionStorage, localStorage]).includes(k), key)).toBeFalsy();
  });
  let meeting;
  await test.step('invalid uploads and export before processing', async () => {
    await page.goto('/app/new');
    const picker = page.locator('input[type=file]');
    await picker.setInputFiles({ name: 'document.txt', mimeType: 'text/plain', buffer: Buffer.from('x') });
    await expect(page.getByText(/Format file ini belum didukung/)).toBeVisible();
    await picker.setInputFiles({ name: 'empty.wav', mimeType: 'audio/wav', buffer: Buffer.alloc(0) });
    await expect(page.getByText(/File ini kosong/)).toBeVisible();
    fixture('oversize');
    const oversizedPath = lab + '/oversize.wav';
    const size = statSync(oversizedPath).size;
    expect(size).toBe((await options()).max_upload_bytes + 2);
    await picker.setInputFiles(oversizedPath);
    await expect(page.getByText(/File terlalu besar/)).toBeVisible();
    const created = await page.request.post(api + '/meetings', {
      headers: { Origin: origin },
      data: { title: 'Belum selesai', source: 'upload', language: 'auto' },
    });
    expect(created.status()).toBe(201);
    const id = (await created.json()).id;
    const rejected = await page.request.post(api + '/meetings/' + id + '/upload-url', {
      headers: { Origin: origin },
      data: { filename: 'oversize.wav', content_type: 'audio/wav', size_bytes: size },
    });
    expect(rejected.status()).toBe(413);
    expect((await rejected.json()).error.code).toBe('file_too_large');
    await page.goto('/app/m/' + id);
    await page.getByRole('tab', { name: 'Transkrip' }).click();
    for (const format of ['TXT', 'MD', 'PDF', 'JSON']) await expect(button(format)).toBeDisabled();
    const removed = await page.request.delete(api + '/meetings/' + id, { headers: { Origin: origin } });
    expect(removed.ok()).toBeTruthy();
  });
  await test.step('short, long and mixed audio upload with deterministic ASR', async () => {
    for (const kind of ['short', 'long', 'mixed']) {
      await page.goto('/app/new');
      await page.locator('input[type=file]').setInputFiles(lab + '/' + kind + '.wav');
      await button('Unggah dan proses').click();
      await page.getByText('Buka rapat', { exact: true }).click({ timeout: 40000 });
      await expect(page.getByText(/Tim memulai proyek bertahap/).first()).toBeVisible();
      meeting = page.url().split('/m/')[1].split('?')[0];
      await page.getByRole('tab', { name: 'Transkrip' }).click();
      await expect(page.locator('#transkrip')).toContainText('Budi akan menyiapkan');
    }
    await page.goto('/app/new');
    await page.locator('input[type=file]').setInputFiles({
      name: 'renamed.wav', mimeType: 'audio/wav', buffer: readFileSync(lab + '/mixed.wav'),
    });
    await button('Unggah dan proses').click();
    await expect(page.getByText(/Isi rekaman yang sama sudah ada/)).toBeVisible();
    await expect(button('Unggah dan proses')).toBeDisabled();
    await page.getByLabel(/Tetap buat rapat baru/).check();
    await expect(button('Unggah dan proses')).toBeEnabled();
    await page.goto('/app/m/' + meeting);
    await page.getByRole('tab', { name: 'Transkrip' }).click();
    for (const format of ['TXT', 'MD', 'PDF', 'JSON']) {
      const file = page.waitForEvent('download');
      await button(format).click();
      const downloaded = readFileSync(await (await file).path(), 'utf8');
      if (format === 'PDF') expect(downloaded.slice(0, 5)).toBe('%PDF-');
      else expect(downloaded).toContain('Budi akan menyiapkan');
    }
    await page.getByRole('tab', { name: 'Tanya' }).click();
    await ask('Berapa anggaran dan siapa yang menyiapkan dokumen?', 'Penanggung jawabnya Budi.');
    await expect(page.locator('.answers')).toContainText('Anggaran lima puluh juta.');
    await expect(page.locator('.answers .suggestions button')).toHaveCount(2);
    await ask('Siapa pergi ke Mars?', 'Tidak ditemukan');
    const second = await browser.newContext();
    await second.request.post(api + '/preview/session', { headers: { Origin: origin } });
    fixture('second');
    expect((await second.request.get(api + '/me')).status()).toBe(200);
    expect((await second.request.get(api + '/meetings/' + meeting)).status()).toBe(404);
    await second.close();
  });
  await test.step('same meeting response through both key locations and missing credentials', async () => {
    const goToAsk = async () => {
      await page.goto('/app/m/' + meeting);
      await page.getByRole('tab', { name: 'Tanya' }).click();
    };
    const question = 'Berapa anggaran dan siapa yang menyiapkan dokumen?';
    const result = page.locator('.answers article').last();
    await goToAsk();
    const beforeByok = await usage();
    await ask(question, 'Penanggung jawabnya Budi.');
    await expect(result).toContainText('kunci browser');
    const afterByok = await usage();
    expect(afterByok.asks_today).toBe(beforeByok.asks_today);
    expect(afterByok.minutes_used).toBe(beforeByok.minutes_used);
    expect(afterByok.input_tokens_used).toBeGreaterThan(beforeByok.input_tokens_used);
    await page.goto('/app/settings?tab=ai#llm');
    await page.locator('#text-storage').selectOption('server');
    await page.locator('#text-key').fill(key);
    await expect(page.locator('#text-model')).toBeEnabled();
    await button('Simpan').click();
    await expect(page.getByText(/Model menjawab melalui kunci server/)).toBeVisible();
    const serverOnly = await browser.newContext({ storageState: await context.storageState() });
    const otherPage = await serverOnly.newPage();
    await otherPage.goto(origin + '/app/m/' + meeting);
    await otherPage.getByRole('tab', { name: 'Tanya' }).click();
    const otherQuestion = otherPage.getByLabel('Pertanyaan', { exact: true });
    await otherQuestion.fill(question);
    await otherQuestion.press('Enter');
    await expect(otherPage.locator('.answers')).toContainText('Penanggung jawabnya Budi.');
    await expect(otherPage.locator('.answers')).toContainText('kunci server');
    await goToAsk();
    fixture('provider-failure');
    await ask(question, 'Penanggung jawabnya Budi.');
    await expect(result).toContainText('kunci browser');
    fixture('remove-connection');
    await goToAsk();
    await ask(question, 'Penanggung jawabnya Budi.');
    await expect(result).toContainText('kunci browser');
    const beforeRecaps = await usage(otherPage);
    await otherPage.reload();
    await otherPage.getByRole('tab', { name: 'Tanya' }).click();
    await otherQuestion.fill(question);
    await otherQuestion.press('Enter');
    await expect(otherPage.locator('.answers')).toContainText('Jawaban ekstraktif dari sumber.');
    const afterRecaps = await usage(otherPage);
    expect(afterRecaps.asks_today).toBe(beforeRecaps.asks_today + 1);
    expect(afterRecaps.minutes_used).toBe(beforeRecaps.minutes_used);
    await otherPage.goto(origin + '/app/usage');
    await expect(otherPage.getByRole('heading', { name: 'Pemakaian & paket' })).toBeVisible();
    await otherPage.reload();
    await expect(otherPage.getByText(new RegExp('AI Recaps(?: hari ini)?: ' + afterRecaps.asks_today + ' dari 50')))
      .toBeVisible();
    await serverOnly.close();
  });
  await test.step('signed-in private Q&A uses the same connection after consent', async () => {
    await page.goto('/app/private');
    await page.getByText('Mulai dengan teks', { exact: true }).click();
    await page.locator('#manual-segment').fill('Keputusan pertama, klien setuju pada anggaran 50 juta rupiah.');
    await button('Tambah segmen').click();
    await page.locator('#manual-segment').fill('Keputusan kedua, Budi akan menyiapkan dokumen.');
    await button('Tambah segmen').click();
    await expect(page.getByText('Groq openai/gpt-oss-20b')).toBeVisible();
    await button('Buat ringkasan').click();
    await expect(page.getByRole('dialog')).toContainText('Groq');
    await button('Kirim dan proses').click();
    await expect(page.getByText(/Ringkasan dari model bahasa/).first()).toBeVisible();
    await page.locator('#private-question').fill('Apa keputusan pertama dan keputusan kedua dalam rapat ini? Sertakan sitasi timestamp.');
    await button('Tanya').click();
    await expect(page.getByRole('dialog')).toContainText('Groq');
    await button('Kirim dan proses').click();
    await expect(page.getByText('Anggaran lima puluh juta.', { exact: false }).first()).toBeVisible();
    await expect(page.getByText(/\[T1\].*50 juta rupiah/)).toBeVisible();
    await expect(page.getByText('Penanggung jawabnya Budi.', { exact: false }).first()).toBeVisible();
    await expect(page.getByText(/\[T2\].*Budi akan menyiapkan dokumen/)).toBeVisible();
    await page.getByRole('button', { name: 'Hapus semua data lokal', exact: true }).click();
    await page.locator('dialog[open]').getByRole('button', { name: 'Hapus semua data lokal' }).click();
    await expect(page.getByText('Semua data privat di perangkat ini sudah dihapus.')).toBeVisible();
  });
  await test.step('reference added, cited and deleted', async () => {
    await page.goto('/app/kb');
    await button('Catatan').click();
    await page.locator('#note-title').fill('Arsip');
    await page.locator('#note-text').fill('Kode arsip Melati untuk dokumen yang disimpan.');
    await button('Simpan catatan').click();
    const remove = page.getByRole('button', { name: /Hapus dokumen Arsip/ });
    await expect(remove).toBeVisible();
    await page.locator('#note-title').fill('Salinan');
    await page.locator('#note-text').fill('Kode arsip Melati untuk dokumen yang disimpan.');
    await button('Simpan catatan').click();
    const warning = page.getByRole('dialog', { name: 'Isi referensi sudah ada' });
    await expect(warning).toBeVisible();
    await expect(page.getByRole('button', { name: /Hapus dokumen Salinan/ })).toHaveCount(0);
    await warning.getByRole('button', { name: 'Batal' }).click();
    await expect(remove).toHaveCount(1);
    await ask('Apa kode arsip?', 'Kode arsipnya Melati.');
    await page.locator('.evidence summary').first().click();
    await expect(page.locator('.evidence blockquote').first()).toContainText('Kode arsip Melati');
    await remove.click();
    await button('Hapus permanen').click();
    await expect(remove).not.toBeVisible();
    await page.reload();
    await ask('Apa kode arsip?', 'Tidak ditemukan');
  });
  await test.step('microphone denial offers recovery and live captures contextual answers', async () => {
    const blocked = await browser.newContext({ storageState: await context.storageState() });
    const noMic = await blocked.newPage();
    await noMic.addInitScript(() => {
      navigator.mediaDevices.getUserMedia = async () => {
        throw new DOMException('Permission blocked for test', 'NotAllowedError');
      };
    });
    await noMic.goto(origin + '/app/live');
    await noMic.getByRole('checkbox').check();
    await noMic.getByRole('button', { name: 'Mulai merekam', exact: true }).click();
    await expect(noMic.getByText(/Izin ditolak.*Mikrofon.*Izinkan/)).toBeVisible();
    await blocked.close();
    await page.goto('/app/live');
    await page.getByRole('checkbox').check();
    await button('Mulai merekam').click();
    await expect(page.getByRole('log')).toContainText('50 juta', { timeout: 35000 });
    await ask('Berapa anggaran?', 'Anggaran lima puluh juta.');
    await expect(page.locator('.answers .suggestions button').first()).toContainText('[L');
    await button('Selesai').click();
    await expect(page.getByText('Rekaman selesai')).toBeVisible();
    await page.getByRole('link', { name: 'Buka detail rapat' }).click();
    await expect(page.getByText(/Tim memulai proyek bertahap/).first()).toBeVisible({ timeout: 25000 });
  });
  await test.step('export, meter enforcement, deletion and old URLs', async () => {
    await page.goto('/app/settings?tab=data');
    const download = page.waitForEvent('download');
    await button('Ekspor semua data saya').click();
    const archive = JSON.parse(readFileSync(await (await download).path(), 'utf8'));
    expect(archive.user.email).toBe(email);
    expect(archive.documents).toHaveLength(0);
    expect(archive.meetings).toHaveLength(4);
    expect(archive.meetings.some((m) => m.source === 'live' && m.status === 'done')).toBeTruthy();
    for (const m of archive.meetings) {
      expect(m.summary.model).toContain('groq/');
      expect(m.summary.action_items[0].owner).toBe('Budi');
      expect(m.segments.length).toBeGreaterThan(0);
    }
    for (const kind of ['llm_in_tokens', 'llm_out_tokens'])
      expect(archive.usage_events.some((e) => e.kind === kind && e.amount > 0 && !e.cost_usd)).toBeTruthy();
    fixture('quota');
    await page.goto('/app/m/' + meeting);
    await page.getByRole('tab', { name: 'Tanya' }).click();
    await ask('Berapa anggaran?', 'Anggaran lima puluh juta.');
    expect((await usage()).asks_today).toBe(50);
    const uid = (await (await page.request.get(api + '/me')).json()).user.id;
    await page.evaluate((id) => new Promise((resolve, reject) => {
      const request = indexedDB.open('recaps-account-ai');
      request.onerror = reject;
      request.onsuccess = () => {
        const tx = request.result.transaction('connections', 'readwrite');
        tx.objectStore('connections').delete(id);
        tx.onerror = reject;
        tx.oncomplete = () => { request.result.close(); resolve(); };
      };
    }), uid);
    await page.reload();
    await page.getByRole('tab', { name: 'Tanya' }).click();
    await ask('Berapa anggaran?', /Kuota|habis/);
    await button('Hapus rapat').click();
    await button('Hapus permanen').click();
    await expect(page).toHaveURL(origin + '/app');
    expect((await page.request.get(api + '/meetings/' + meeting)).status()).toBe(404);
    for (const target of [meeting, randomUUID()]) {
      await page.goto('/app/m/' + target);
      await expect(page.getByText('Rapat tidak ditemukan atau sudah dihapus.')).toBeVisible();
    }
    await page.goto('/app/settings?tab=data');
    await button('Hapus akun saya').click();
    await page.locator('dialog[open] input').fill(changed);
    await button('Hapus akun permanen').click();
    await expect(page).toHaveURL(origin + '/');
    fixture('deleted');
    expect((await options()).registration_remaining).toBe(20);
    await login(changed, 401);
  });
});
