import { randomUUID } from 'node:crypto';
import { test, expect } from '@playwright/test';
import { readFileSync } from 'node:fs';
const sample = JSON.parse(
  readFileSync(new URL('../src/lib/proposal.json', import.meta.url), 'utf8'),
);

const baseURL = 'http://127.0.0.1:3210';
const voice = process.env.RECAPS_SAMPLE_WAV;
test.use({
  baseURL,
  serviceWorkers: 'block',
  viewport: { width: 1360, height: 880 },
  launchOptions: {
    channel: process.env.BROWSER_CHANNEL || undefined,
    args: [
      '--use-fake-device-for-media-stream',
      '--use-fake-ui-for-media-stream',
      ...(voice ? ['--use-file-for-fake-audio-capture=' + voice] : []),
    ],
  },
});
test.setTimeout(150000);
test.beforeEach(async ({ request, page }) => {
  const config = await request.get('http://127.0.0.1:8000/api/v1/auth/options');
  expect((await config.json()).preview).toBe(true);
  page.setDefaultTimeout(24000);
});
const button = (page, name) => page.getByRole('button', { name, exact: true });
const tab = (page, name) => page.getByRole('tab', { name });
async function enter(page) {
  await page.goto('/login');
  await page.locator('.sample-entry').click();
  await expect(page.locator('.records a')).toHaveCount(3);
}

test('new local account, session cookie, password change, login and confirmed deletion', async ({
  page,
  context,
}) => {
  const email = 'check-' + randomUUID() + '@example.com';
  const password = randomUUID();
  const updated = randomUUID();
  await page.goto('/register');
  await page.locator('#email').fill(email);
  await page.locator('#password').fill(password);
  await page.getByRole('checkbox').check();
  await button(page, 'Buat akun').click();
  await expect(page).toHaveURL(/onboarding/);
  const cookie = (await context.cookies()).find((c) => c.name === 'recaps_preview_session');
  expect(cookie?.httpOnly).toBeTruthy();
  expect(cookie?.sameSite).toBe('Lax');
  for (let i = 0; i < 2; i++) await button(page, 'Lanjut').click();
  await button(page, 'Lewati').click();
  await expect(page.getByText('Belum ada catatan rapat')).toBeVisible();
  await page.goto('/login');
  await expect(page.locator('.sample-entry')).toContainText('Buka ruang saya');
  await expect(button(page, 'Keluar dan coba ruang contoh')).toBeVisible();
  await page.locator('.sample-entry').click();
  await expect(page.getByText('Belum ada catatan rapat')).toBeVisible();
  await page.goto('/app/settings');
  await button(page, 'Ganti kata sandi').click();
  await page.locator('#current').fill(password);
  await page.locator('#new').fill(updated);
  await button(page, 'Simpan kata sandi').click();
  await expect(page.getByText(/Kata sandi diperbarui/)).toBeVisible();
  await button(page, 'Keluar').click();
  await expect(page).toHaveURL(baseURL + '/');
  await page.goto('/app/settings');
  await expect(page).toHaveURL(/login\?next=/);
  await page.locator('#email').fill(email);
  await page.locator('#password').fill(updated);
  await button(page, 'Masuk').click();
  await button(page, 'Data saya').click();
  await button(page, 'Hapus akun saya').click();
  await page.locator('dialog[open] input').fill(updated);
  await button(page, 'Hapus akun permanen').click();
  await expect(page).toHaveURL(baseURL + '/');
  expect((await context.cookies()).some((c) => c.name === 'recaps_preview_session')).toBeFalsy();
});

test('returning to the preview resumes the same sample without resetting its data', async ({
  page,
}) => {
  await enter(page);
  const id = await page.locator('.records a').first().getAttribute('href');
  await page.goto('/login');
  const resume = page.locator('.sample-entry');
  await expect(resume).toContainText('Lanjutkan ruang contoh');
  await resume.click();
  await expect(page.locator('.records a')).toHaveCount(3);
  await expect(page.locator('.records a').first()).toHaveAttribute('href', id);
  await page.goto('/app/settings');
  await expect(page.getByText('Contoh lokal')).toBeVisible();
  await expect(page.getByText('Email belum terverifikasi')).toHaveCount(0);
});

test('shared sample, keyboard search, real document citations and saved tasks', async ({
  page,
}) => {
  await enter(page);
  await button(page, 'Sembunyikan bilah samping').click();
  await page.keyboard.press('Control+k');
  await page.getByLabel('Kata pencarian').fill('proposal');
  await expect(page.locator('.quick-list a')).toHaveCount(1);
  await page.keyboard.press('Enter');
  await tab(page, 'Tanya').click();
  await expect(page.locator('.speech-row')).toHaveCount(4);
  for (const [i, line] of sample.lines.entries())
    await expect(page.locator('.speech-row').nth(i)).toContainText(line);
  const ask = page.getByLabel('Pertanyaan', { exact: true });
  await ask.fill('Berapa anggaran maksimal untuk proyek?');
  await ask.press('Enter');
  await page.locator('.evidence summary').first().click();
  await expect(page.locator('.evidence blockquote').first()).toContainText(sample.quote);
  await tab(page, /Aksi/).click();
  const task = page.locator('#action-1');
  await expect(task).not.toBeChecked();
  const saved = page.waitForResponse(
    (response) =>
      response.request().method() === 'PATCH' && response.url().endsWith('/tasks/1'),
  );
  await task.click();
  await expect(task).toBeChecked();
  expect((await saved).ok()).toBe(true);
  await expect(page.getByText('1 dari 2 tugas selesai')).toBeVisible();
  await page.reload();
  await tab(page, /Aksi/).click();
  await expect(task).toBeChecked();
  await page.setViewportSize({ width: 390, height: 844 });
  await button(page, 'Buka menu').click();
  await page.getByRole('dialog').getByRole('link', { name: 'Referensi' }).click();
  await expect(page.getByText(sample.filename).first()).toBeVisible();
});

test('rename, correct, export and delete a sample meeting', async ({ page }) => {
  await enter(page);
  await page.locator('.records a').filter({ hasText: sample.title }).click();
  await button(page, 'Ubah judul').click();
  await page.locator('#rename').fill('Rencana Jumat');
  await button(page, 'Simpan').click();
  await expect(page.getByRole('heading', { name: 'Rencana Jumat' })).toBeVisible();
  await tab(page, 'Transkrip').click();
  await button(page, 'Edit').first().click();
  await page.locator('#edit-0').fill('Kirim proposal sebelum Jumat sore.');
  await button(page, 'Simpan koreksi').click();
  await expect(page.locator('#transkrip')).toContainText('sudah diedit');
  await page.reload();
  await tab(page, 'Transkrip').click();
  await expect(page.locator('#transkrip')).toContainText('Kirim proposal sebelum Jumat sore.');
  for (const kind of ['TXT', 'MD']) {
    const file = page.waitForEvent('download');
    await button(page, kind).click();
    const path = await (await file).path();
    expect(readFileSync(path, 'utf8')).toContain('Kirim proposal sebelum Jumat sore.');
  }
  await button(page, 'Hapus rapat').click();
  await button(page, 'Hapus permanen').click();
  await expect(page.locator('.records a')).toHaveCount(2);
  await expect(page.locator('.records')).not.toContainText('Rencana Jumat');
});

test('transcribe a synthetic WAV through a real upload and live WebSocket', async ({ page }) => {
  test.skip(!voice, 'Set RECAPS_SAMPLE_WAV to an absolute path to the spoken English test WAV.');
  await enter(page);
  await page.goto('/app/new');
  await page.locator('input[type=file]').setInputFiles(voice);
  await page.locator('#language').selectOption('en');
  await button(page, 'Unggah dan proses').click();
  await page.getByText('Buka rapat', { exact: true }).click({ timeout: 75000 });
  await tab(page, 'Transkrip').click();
  await expect(page.locator('#transkrip')).toContainText(/proposal|Friday|budget/i);
  await page.goto('/app/live');
  await page.getByRole('checkbox').check();
  await button(page, 'Mulai merekam').click();
  // Wait for the sentence the question actually refers to, not the earlier budget fragment.
  await expect(page.getByRole('log')).toContainText(/proposal.*Friday/i, { timeout: 45000 });
  await page.getByLabel('Pertanyaan', { exact: true }).fill('When will the proposal be sent?');
  await button(page, 'Tanya').click();
  await expect(page.locator('.ask .incoming')).toContainText(/Friday/i, { timeout: 12000 });
  await expect(page.locator('.ask .suggestions button').first()).toBeVisible();
  await button(page, 'Selesai').click();
  await expect(page.getByText('Rekaman selesai')).toBeVisible();
});
