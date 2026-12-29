import { mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium, expect, test } from '@playwright/test';

test('the unpacked extension opens both screens and saves its connection', async () => {
  test.setTimeout(60_000);
  const directory = fileURLToPath(new URL('../../extension/dist', import.meta.url));
  const profile = await mkdtemp(join(tmpdir(), 'recaps-extension-'));
  try {
    const context = await chromium.launchPersistentContext(profile, {
      channel: 'chromium',
      executablePath: process.env.EXTENSION_CHROMIUM_PATH,
      args: [`--disable-extensions-except=${directory}`, `--load-extension=${directory}`],
    });
    try {
      const worker = context.serviceWorkers()[0] ?? await context.waitForEvent('serviceworker');
      const extension = new URL(worker.url());
      const base = `chrome-extension://${extension.host}`;
      const page = context.pages()[0];
      const errors = [];
      page.on('pageerror', (error) => errors.push(error.message));

      await page.goto(base + '/options.html');
      await page.setViewportSize({ width: 320, height: 810 });
      await expect(page.getByLabel('Alamat API')).not.toHaveValue('');
      const originalServer = await page.getByLabel('Alamat API').inputValue();
      const token = 'synthetic-test-token';
      await page.getByLabel('Token ekstensi').fill(token);
      await page.getByLabel('Alamat API').fill('http://example.com');
      await page.getByRole('button', { name: 'Simpan' }).click();
      await expect(page.getByText('Gunakan alamat HTTPS', { exact: false })).toBeVisible();
      await page.getByLabel('Alamat API').fill(originalServer);
      await page.getByRole('button', { name: 'Simpan' }).click();
      await expect(page.getByText('Pengaturan tersimpan.')).toBeVisible();
      await page.reload();
      await expect(page.getByLabel('Token ekstensi')).toHaveValue(token);

      await page.goto(base + '/sidepanel.html');
      const record = page.getByRole('button', { name: 'Mulai merekam' });
      const consent = page.getByRole('checkbox');
      await expect(record).toBeDisabled();
      await expect(page.getByRole('button', { name: 'Tanya', exact: true })).toBeDisabled();
      await consent.focus();
      await page.keyboard.press('Space');
      await expect(record).toBeEnabled();
      await page.reload();
      await expect(consent).not.toBeChecked();
      await expect(record).toBeDisabled();

      for (const colorScheme of ['dark', 'light']) {
        await page.emulateMedia({ colorScheme, reducedMotion: 'reduce' });
        for (const screen of ['sidepanel', 'options']) {
          await page.goto(base + '/' + screen + '.html');
          await expect(page.locator('main')).toBeVisible();
          await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth))
            .toBeLessThanOrEqual(321);
          const icon = page.locator('.brand img');
          await expect.poll(() => icon.evaluate((image) => image.naturalWidth)).toBeGreaterThan(0);
        }
      }
      expect(errors).toEqual([]);
    } finally {
      await context.close();
    }
  } finally {
    await rm(profile, { recursive: true, force: true });
  }
});
