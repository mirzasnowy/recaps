import { test, expect } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';

const origin = process.env.WEB_ORIGIN || 'http://127.0.0.1:3210';
const date = '2026-12-20T03:00:00Z';
const meeting = {
  id: 'demo',
  title: 'Rencana peluncuran',
  duration_sec: 560,
  source: 'live',
  status: 'done',
  created_at: date,
  use_kb: true,
};
test('final transcript and export appear without reloading after processing', async ({ page }) => {
  let processing = true;
  await page.route('**/meetings/demo', route => route.fulfill({
    json: { ...meeting, source: 'upload', status: processing ? 'processing' : 'done' },
  }));
  await page.route('**/meetings/demo/transcript', route => route.fulfill({
    json: processing ? { segments: [] } : transcript,
  }));
  const initial = page.waitForResponse('**/meetings/demo/transcript');
  await page.goto('/app/m/demo');
  await initial;
  processing = false;
  await page.getByRole('tab', { name: 'Transkrip' }).click();
  await expect(page.getByRole('button', { name: 'TXT', exact: true })).toBeEnabled({ timeout: 12000 });
  await expect(page.locator('#transkrip')).toContainText(transcript.segments[0].text);
});

test('Plus correction requires explicit review and disappears after downgrade', async ({ page }) => {
  let plus = true;
  let reviewed = false;
  const item = { id: 7, start_ms: 1000, state: 'pending', before: 'Pos gres', proposed: 'PostgreSQL',
    confidence: 60, reason: 'Glosarium' };
  await page.route('**/meetings/demo/transcript', route => route.fulfill({
    json: { ...transcript, can_correct: plus, version: 0 },
  }));
  await page.route('**/api/v1/glossary', route => route.fulfill({ json: { items: [] } }));
  await page.route('**/meetings/demo/corrections', route => route.fulfill({
    json: { version: 0, items: [item] },
  }));
  await page.route('**/meetings/demo/corrections/review', route => {
    expect(route.request().postDataJSON()).toEqual({ ids: [7], decision: 'accept', version: 0 });
    reviewed = true;
    plus = false;
    return route.fulfill({ status: 403, json: { error: { code: 'plus_required' } } });
  });
  await page.goto('/app/m/demo');
  await page.getByRole('tab', { name: 'Transkrip' }).click();
  await page.getByText('Tinjau koreksi Plus', { exact: false }).click();
  await expect(page.locator('del')).toHaveText(item.before);
  await expect(page.locator('ins')).toHaveText(item.proposed);
  expect(reviewed).toBe(false);
  await page.getByRole('button', { name: 'Terima', exact: true }).click();
  await expect(page.getByText('Tinjau koreksi Plus', { exact: false })).toHaveCount(0);
  expect(reviewed).toBe(true);
});

const transcript = {
  segments: [{ idx: 0, start_ms: 1000, end_ms: 5000, speaker: 'Dina', text: 'Proposal dikirim hari Jumat.' }],
};
const user = {
  id: 'u',
  email: 'dina@example.test',
  email_verified: true,
  plan: 'free',
  profile_text: 'Product design',
  audio_retention_days: 0,
  transcript_retention_days: 90,
  default_mode: 'cloud',
};
const usage = {
  plan: 'free',
  minutes_used: 75,
  minutes_limit: 300,
  asks_today: 8,
  asks_limit: 50,
  docs_count: 1,
  docs_limit: 20,
  kb_bytes: 4400,
  kb_bytes_limit: 50000000,
};
const answers =
  'event: token\ndata: {"t":"Jumat [T1]."}\n\nevent: citations\ndata: {"items":[{"ref":"T1","type":"transcript","start_ms":1000}]}\n\nevent: done\ndata: {"qa_id":8}\n\n';

test.setTimeout(75000);
test.describe.configure({ mode: 'parallel' });
test.use({
  baseURL: origin,
  serviceWorkers: 'block',
  launchOptions: {
    channel: process.env.BROWSER_CHANNEL || undefined,
    args: [
      '--use-fake-device-for-media-stream',
      '--use-fake-ui-for-media-stream',
      '--enable-unsafe-swiftshader',
    ],
  },
});
test.beforeEach(async ({ page }) => {
  const documents = [{ id: 'f', filename: 'Penawaran.pdf', status: 'indexed', bytes: 4400, created_at: date }];
  let pendingDocument;
  await page.route('**/api/v1/**', async (route) => {
    const req = route.request();
    const path = new URL(req.url()).pathname.slice('/api/v1'.length);
    const headers = {
      'access-control-allow-origin': origin,
      'access-control-allow-credentials': 'true',
      'access-control-allow-headers': 'content-type',
      'access-control-allow-methods': 'GET,POST,PUT,DELETE,PATCH,OPTIONS',
    };
    if (req.method() === 'OPTIONS') return route.fulfill({ status: 204, headers });
    if (path.endsWith('/ask'))
      return route.fulfill({ headers, contentType: 'text/event-stream', body: answers });
    if (path === '/documents/upload-url') {
      const { filename, size_bytes } = req.postDataJSON();
      pendingDocument = { id: 'uploaded', filename, status: 'indexed', bytes: size_bytes, created_at: date };
    }
    if (path === '/documents/uploaded/complete-upload' && pendingDocument) {
      documents.unshift(pendingDocument);
      pendingDocument = undefined;
    }
    const resources = {
      '/me': { user },
      '/auth/login': { user },
      '/auth/sessions': { sessions: [] },
      '/auth/options': { registration_open: true, plans: {
        free: { minutes_per_month: 300, max_meeting_minutes: 90, asks_per_day: 50,
          max_docs: 20, max_kb_bytes: 50_000_000 },
        plus: { minutes_per_month: 1500, max_meeting_minutes: 180, asks_per_day: 500,
          max_docs: 200, max_kb_bytes: 1_000_000_000 },
      } },
      '/auth/register': { user },
      '/usage': usage,
      '/meetings':
        req.method() === 'POST'
          ? meeting
          : {
              items: [meeting, { ...meeting, id: 'archive', title: 'Tinjauan produk', source: 'upload' }],
              next_cursor: null,
            },
      '/meetings/demo': meeting,
      '/meetings/demo/transcript': transcript,
      '/meetings/demo/summary': {
        summary_md: '## Keputusan\nKirim proposal hari Jumat.',
        action_items: [{ task: 'Kirim proposal', owner: 'Dina', ref_start_ms: 1000 }],
      },
      '/documents': { items: documents },
      '/api-tokens': { items: [] },
      '/live/ws-ticket': { ticket: 'mock', ws_url: 'ws://127.0.0.1:3210/ws/live?ticket=mock' },
      '/meetings/demo/upload-url': { url: origin + '/api/v1/fake-put' },
      '/documents/upload-url': { id: 'uploaded', url: origin + '/api/v1/fake-put' },
    };
    await route.fulfill({ headers, json: resources[path] ?? { ok: true } });
  });
  await page.route(/\/(healthz|readyz)$/, (r) =>
    r.fulfill({ headers: { 'Access-Control-Allow-Origin': '*' }, json: { ok: true } }),
  );
});

function authResponse(route, json, status = 200) {
  if (route.request().method() === 'OPTIONS') return route.fallback();
  return route.fulfill({
    status,
    json,
    headers: { 'Access-Control-Allow-Origin': origin, 'Access-Control-Allow-Credentials': 'true' },
  });
}

test('private local answer includes both explicitly numbered decisions in one note', async ({ page }) => {
  await page.route('**/api/v1/me', (route) => authResponse(route, { error: { code: 'not_authenticated' } }, 401));
  await page.goto('/app/private?start=text');
  await page.locator('#manual-segment').fill('Keputusan pertama, pendaftaran ditutup. Keputusan kedua, unggah diawasi Luna.');
  await page.getByRole('button', { name: 'Tambah segmen' }).click();
  await page.getByPlaceholder('Tanya apa saja tentang rapat ini…').fill('Apa keputusan pertama dan keputusan kedua dalam rapat ini? Sertakan sitasi timestamp.');
  await page.getByRole('button', { name: 'Tanya', exact: true }).click();
  const hits = page.locator('[aria-live="polite"] li');
  await expect(hits).toHaveCount(2);
  await expect(hits.nth(0)).toContainText('pendaftaran ditutup');
  await expect(hits.nth(1)).toContainText('unggah diawasi Luna');
  await expect(hits.getByRole('button', { name: '[0:00]', exact: true })).toHaveCount(2);
});

test('after registration the check-email page survives reload without onboarding', async ({ page }) => {
  await page.route('**/api/v1/auth/register', route => authResponse(route, { user }, 201));
  await page.goto('/register');
  await page.locator('#email').fill('signup@example.org');
  await page.locator('#password').fill('example-only-123');
  await page.getByRole('checkbox').check();
  await page.getByRole('button', { name: 'Buat akun' }).click();
  await expect(page).toHaveURL(/\/verify-email$/);
  await page.reload();
  await expect(page.getByRole('heading', { name: 'Cek email verifikasi' })).toBeVisible();
  await expect(page.locator('form')).toHaveCount(0);
});

test('shows remaining seats and handles the last seat taken during signup', async ({ page }) => {
  await page.route('**/api/v1/auth/options', route => authResponse(route, {
    registration_open: true, registration_limit: 20, registration_remaining: 1,
  }));
  await page.route('**/api/v1/auth/register', route => authResponse(route, {
    error: { code: 'registration_full' },
  }, 409));
  await page.goto('/register');
  await expect(page.getByText('Sisa 1 dari 20 kursi')).toBeVisible();
  await page.locator('#email').fill('seat@example.org');
  await page.locator('#password').fill('example-only-123');
  await page.getByRole('checkbox').check();
  await page.getByRole('button', { name: 'Buat akun' }).click();
  await expect(page.getByText('Sisa 0 dari 20 kursi')).toBeVisible();
  await expect(page.locator('form')).toHaveCount(0);
});

test('closed registration keeps existing accounts and private access available', async ({ page }) => {
  await page.route('**/api/v1/auth/options', (route) =>
    authResponse(route, { registration_open: false, google: true }),
  );
  for (const path of ['/', '/pricing', '/login']) {
    const loaded = page.waitForResponse('**/api/v1/auth/options');
    await page.goto(path);
    await loaded;
    const action = path === '/login' ? 'Lanjutkan dengan Google' : 'Masuk ke akun';
    await expect(page.getByRole('link', { name: action, exact: true })).toBeVisible();
    await expect(page.locator('a[href="/register"]')).toHaveCount(0);
  }
  await page.setViewportSize({ width: 320, height: 700 });
  await page.goto('/register');
  await expect(page.getByRole('heading', { name: 'Pendaftaran ditutup' })).toBeVisible();
  await expect(page.locator('form, input, a[href*="/auth/google"]')).toHaveCount(0);
  await expect(page.getByRole('link', { name: 'Lanjutkan tanpa akun' })).toHaveAttribute('href', '/app');
  const login = page.getByRole('link', { name: 'Masuk ke akun' });
  await expect(login).toHaveAttribute('href', '/login');
  await login.focus();
  await page.keyboard.press('Enter');
  await expect(page.locator('#email')).toBeVisible();
  await page.goto('/register?verify_token=example');
  await expect(page.getByText(/Email kamu terverifikasi/)).toBeVisible();
});

test('registration waits for an explicit answer and retries after a failed check', async ({ page }) => {
  let respond;
  const pending = new Promise((resolve) => { respond = resolve; });
  let attempts = 0;
  await page.route('**/api/v1/auth/options', async (route) => {
    attempts++;
    if (attempts === 1) {
      await pending;
      return authResponse(route, {}, 503);
    }
    if (attempts === 2) return authResponse(route, {});
    return authResponse(route, { registration_open: true });
  });
  await page.goto('/register', { waitUntil: 'domcontentloaded' });
  await expect(page.getByText(/Memeriksa pendaftaran/)).toBeVisible();
  await expect(page.locator('form')).toHaveCount(0);
  respond();
  const retry = page.getByRole('button', { name: 'Coba lagi' });
  await expect(retry).toBeEnabled();
  await expect(page.locator('form')).toHaveCount(0);
  await retry.click();
  await expect.poll(() => attempts).toBe(2);
  await expect(retry).toBeEnabled();
  await expect(page.locator('form')).toHaveCount(0);
  await retry.click();
  await expect(page.locator('#email')).toBeVisible();
});

test('registration closes during submission and removes stale sign-up links', async ({ page }) => {
  await page.route('**/api/v1/auth/register', (route) =>
    authResponse(route, { error: { code: 'registration_closed' } }, 403),
  );
  await page.goto('/register');
  await page.locator('#email').fill('closed@example.org');
  await page.locator('#password').fill('example-only-123');
  await page.getByRole('checkbox').check();
  await page.getByRole('button', { name: 'Buat akun' }).click();
  await expect(page.getByRole('heading', { name: 'Pendaftaran ditutup' })).toBeVisible();
  await expect(page.locator('form')).toHaveCount(0);
  await page.getByRole('link', { name: 'Masuk ke akun' }).click();
  await expect(page.locator('#email')).toBeVisible();
  await expect(page.locator('a[href="/register"]')).toHaveCount(0);
});

const routes = [
  '/',
  '/pricing',
  '/login',
  '/register',
  '/onboarding',
  '/privacy',
  '/terms',
  '/status',
  '/offline.html',
  '/app',
  '/app/new',
  '/app/live',
  '/app/private',
  '/app/settings?tab=ai',
  '/app/settings?tab=cloud',
  '/app/kb',
  '/app/usage',
  '/app/settings',
  '/app/m/demo',
  '/missing-page',
];

for (const [width, colorScheme] of [
  [1360, 'light'],
  [390, 'dark'],
  [320, 'light'],
]) {
  test('responsive routes ' + width + ' ' + colorScheme, async ({ page }, info) => {
    test.setTimeout(260000);
    const errors = [];
    page.on('pageerror', (e) => errors.push(page.url() + ' ' + e.message));
    await page.setViewportSize({ width, height: 880 });
    await page.emulateMedia({ colorScheme, reducedMotion: 'reduce' });
    await page.addInitScript((s) => localStorage.setItem('recaps-theme', s), colorScheme);
    for (const path of routes) {
      await page.goto(path, { waitUntil: 'domcontentloaded' });
      await expect(page.locator('main h1').first(), path).toBeAttached({ timeout: 25000 });
      await page.evaluate(() => document.fonts.ready);
      if (path === '/app') await expect(page.locator('.records').getByText(meeting.title)).toBeVisible();
      if (path === '/status') await expect(page.getByText('Koneksi API')).toBeVisible();
      if (path === '/app/m/demo') await expect(page.getByRole('tab', { name: 'Tanya' })).toBeVisible();
      if (path === '/app/kb') await expect(page.getByText('Penawaran.pdf')).toBeVisible();
      if (['/app/new', '/app/live', '/app/private', '/app/kb', '/app/usage', '/app/settings'].includes(path)) {
        const art = page.locator('.room-heading > svg');
        const height = width <= 640 ? 40 : 52;
        const square = path === '/app/usage' || path === '/app/settings';
        await expect(art, path).toHaveCSS('height', height + 'px');
        await expect(art, path).toHaveCSS('width', (square ? height : height * 2) + 'px');
      }
      expect
        .soft(await page.evaluate(() => document.documentElement.scrollWidth), path)
        .toBeLessThanOrEqual(width + 1);
      if (process.env.SNAPSHOTS)
        await page.screenshot({
          path: info.outputPath((path.replaceAll('/', '-') || 'home') + '.png'),
          fullPage: path !== '/',
        });
      if (width !== 320 && process.env.CHECK_A11Y) {
        const { violations } = await new AxeBuilder({ page })
          .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
          .analyze();
        expect
          .soft(
            violations.map((v) => [
              v.id,
              v.nodes.slice(0, 3).map((n) => [n.target.join(' '), n.failureSummary?.slice(-165)]),
            ]),
            path,
          )
          .toEqual([]);
      }
    }
    expect(errors).toEqual([]);
  });
}
test('account recovery and verification handle success and expired links', async ({ page }) => {
  await page.goto('/login');
  await page.getByRole('button', { name: 'Lupa kata sandi?' }).click();
  await page.locator('#email').fill('demo@example.com');
  await page.getByRole('button', { name: 'Kirim tautan reset' }).click();
  await expect(page.getByText(/Cek kotak masukmu/)).toBeVisible();
  await page.goto('/login?reset_token=example');
  await page.locator('#password').fill('example-only-123');
  await page.getByRole('button', { name: 'Simpan kata sandi baru' }).click();
  await expect(page.getByText(/Kata sandi berhasil diganti/)).toBeVisible();
  await page.goto('/register?verify_token=example');
  await expect(page.getByText(/Email kamu terverifikasi/)).toBeVisible();
  await page.route('**/api/v1/auth/verify-email', (route) =>
    route.request().method() === 'OPTIONS'
      ? route.fallback()
      : route.fulfill({
          status: 400,
          json: { error: { code: 'invalid_token' } },
          headers: {
            'Access-Control-Allow-Origin': origin,
            'Access-Control-Allow-Credentials': 'true',
          },
        }),
  );
  await page.goto('/register?verify_token=expired');
  await expect(page.getByText(/sudah kedaluwarsa/)).toBeVisible();
  await expect(page).toHaveURL(/\/verify-email$/);
  await expect(page.getByRole('button', { name: 'Kirim ulang tautan' })).toBeVisible();
});

test('room illustrations animate their parts and respect reduced motion', async ({ page }) => {
  test.setTimeout(120000);
  for (const [path, parts] of [
    ['live', { '.pixel-bar': 'pixel-level' }],
    ['new', { '.pixel-item': 'pixel-arrive', '.cloud-arrow': 'cloud-lift' }],
    ['kb', { '.note-bima': 'bima-hop', '.note-balloon': 'note-pop', '.note-line': 'note-write' }],
    ['private', { '.private-hat': 'hat-tip', '.private-glasses': 'adjust-glasses', '.lens-glint': 'lens-shine' }],
  ]) {
    await page.emulateMedia({ reducedMotion: 'no-preference' });
    await page.goto('/app/' + path);
    const art = page.locator('.room-heading .room-illustration');
    await expect(art).toBeVisible();
    await expect(art.locator('image')).toHaveCount(path === 'kb' ? 1 : 0);
    if (path === 'kb') await expect(art.locator('image')).toHaveAttribute('href', '/images/bima.webp');
    if (path === 'live') await expect(art.locator('.pixel-bar')).toHaveCount(6);
    for (const [part, animation] of Object.entries(parts)) {
      await expect(art.locator(part).first()).toHaveCSS('animation-name', animation);
    }
    await page.emulateMedia({ reducedMotion: 'reduce' });
    await expect.poll(() => art.evaluate((svg) => svg.getAnimations({ subtree: true }).length)).toBe(0);
  }
});

test('local audio stays playable after reopening a private session', async ({ page }) => {
  await page.goto('/app/private');
  await page.getByRole('button', { name: 'File', exact: true }).click();
  await expect(page.locator('#start-file')).toBeVisible();
  const wav = Buffer.alloc(3244);
  wav.write('RIFF');
  wav.writeUInt32LE(wav.length - 8, 4);
  wav.write('WAVEfmt ', 8);
  wav.writeUInt32LE(16, 16);
  wav.writeUInt16LE(1, 20);
  wav.writeUInt16LE(1, 22);
  wav.writeUInt32LE(16000, 24);
  wav.writeUInt32LE(32000, 28);
  wav.writeUInt16LE(2, 32);
  wav.writeUInt16LE(16, 34);
  wav.write('data', 36);
  wav.writeUInt32LE(wav.length - 44, 40);
  await page
    .locator('#private-file')
    .setInputFiles({ name: 'Latihan.wav', mimeType: 'audio/wav', buffer: wav });
  const audio = page.locator('#private-audio');
  await expect.poll(() => audio.evaluate((a) => a.duration)).toBeCloseTo(0.1);
  await page.reload();
  await page.getByRole('button', { name: /Latihan.*ada audio/ }).click();
  await expect.poll(() => audio.evaluate((a) => a.duration)).toBeCloseTo(0.1);
});

test('hero omits the source icon row and keeps the demo label white', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto('/');
  await expect(page.locator('.hero-sources')).toHaveCount(0);
  const label = page.locator('.window-top span').first();
  await expect(label).toContainText('Demo interaktif');
  await expect(label.locator('svg')).toBeVisible();
  await expect(label).toHaveCSS('color', 'rgb(255, 255, 255)');
  await expect(label.locator('svg')).toHaveCSS('color', 'rgb(255, 255, 255)');
});

test('pricing and usage share quotas and do not offer an unavailable checkout', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto('/');
  await page.getByRole('link', { name: 'Bandingkan paket' }).click();
  await expect(page).toHaveURL(/\/pricing$/, { timeout: 25000 });
  const plans = page.locator('.plan-pass');
  const plus = page.locator('[data-plan="plus"]');
  const enterprise = page.locator('[data-plan="enterprise"]');
  await expect(plans).toHaveCount(3);
  await expect(plans.locator('.ticket-trail')).toHaveCount(0);
  await expect(enterprise.locator('.ticket-crown')).toBeVisible();
  await expect(enterprise.locator('img.friend')).toHaveAttribute('src', '/images/lila.webp');
  await expect(enterprise).toContainText('Dalam rencana');
  await expect(enterprise.locator('a, button')).toHaveCount(0);
  const benefits = await plans.locator('li').allTextContents();
  expect(benefits).toHaveLength(15);
  await expect(plus).toContainText('Rp99.000');
  await expect(plus).toContainText('pembayaran belum dibuka');
  await expect(plans.first().getByRole('link')).toHaveAttribute('href', '/register');
  await plus.getByRole('link').click();
  await expect(page).toHaveURL(/\/app\/usage$/, { timeout: 25000 });
  await expect(enterprise).toContainText('Harga belum ditetapkan');
  await expect(enterprise.locator('a, button')).toHaveCount(0);
  expect(await plans.evaluateAll((nodes) => new Set(nodes.map((el) => el.offsetTop)).size)).toBe(1);
  await expect(plans.first()).toContainText('Paket aktif');
  await expect(plus).toContainText('Plus belum tersedia');
  await expect(plans.locator('button')).toHaveCount(0);
  await expect(plans.locator('li')).toHaveText(benefits);
  await expect(page.locator('.meters progress')).toHaveCount(4);
});

test('sidebar match loads only when visible, rests after two passes and respects motion changes', async ({ page }) => {
  const sheets = [];
  const warnings = [];
  page.on('request', (req) => {
    if (req.url().endsWith('/images/rail-match.webp')) sheets.push(req.url());
  });
  page.on('console', (msg) => {
    if (msg.type() === 'error' && /hydrat|react error #(418|425)/i.test(msg.text())) warnings.push(msg.text());
  });
  await page.setViewportSize({ width: 1360, height: 865 });
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto('/app/private');
  const scene = page.locator('aside .rail-play');
  await expect(page.locator('aside .balance')).toBeVisible();
  await expect(scene).toHaveCSS('background-image', /rail-rest\.webp/);
  await scene.hover();
  expect(sheets).toHaveLength(0);
  await page.setViewportSize({ width: 1360, height: 660 });
  await expect(scene).toBeHidden();
  await page.emulateMedia({ reducedMotion: 'no-preference' });
  await page.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))));
  expect(sheets).toHaveLength(0);
  await page.setViewportSize({ width: 1360, height: 865 });
  await expect(scene).toHaveClass(/playing/, { timeout: 15000 });
  await expect(page.locator('.rail-play.playing')).toHaveCount(1);
  const snapshot = () => scene.evaluate((canvas) => canvas.toDataURL());
  const first = await snapshot();
  await expect.poll(async () => (await snapshot()) !== first).toBe(true);
  await expect(scene).not.toHaveClass(/playing/, { timeout: 9000 });
  await page.mouse.move(0, 0);
  await scene.hover();
  await expect(scene).toHaveClass(/playing/);
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await expect(scene).not.toHaveClass(/playing/);
  expect(sheets).toHaveLength(1);
  expect(warnings).toEqual([]);
});

test('plan hover animates mascots but lifts only an actionable upgrade', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'no-preference' });
  const card = (plan) => page.locator(`[data-plan="${plan}"]`);
  const plus = card('plus');
  async function checkHover(plan, lifts, motion = true) {
    const item = card(plan);
    await page.mouse.move(0, 0);
    await expect(item).toHaveCSS('transform', 'none');
    const shadow = await item.evaluate((node) => getComputedStyle(node).boxShadow);
    await item.locator('li').first().hover();
    const mascot = item.locator('.ticket-mascot');
    if (motion) await expect(mascot).not.toHaveCSS('transform', 'none');
    else await expect(mascot).toHaveCSS('transform', 'none');
    await item.evaluate(async (node) => {
      await Promise.all(node.getAnimations({ subtree: true }).map((animation) => animation.finished));
    });
    await expect(item).toHaveCSS('transform', lifts ? 'matrix(1, 0, 0, 1, 0, -6)' : 'none');
    await expect(item).toHaveCSS('scale', 'none');
    await expect(item).toHaveCSS('box-shadow', shadow);
  }
  await page.goto('/pricing');
  await checkHover('free', false);
  await checkHover('plus', true);
  await expect(plus).toHaveCSS('transition-duration', '0.2s');
  await expect(plus).toHaveCSS('transition-timing-function', 'ease');
  await checkHover('enterprise', false);
  await expect(card('enterprise').locator('.crown-jewel')).not.toHaveCSS('transform', 'none');
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await checkHover('plus', false, false);
  await page.emulateMedia({ reducedMotion: 'no-preference' });
  await page.goto('/app/usage');
  await expect(plus).toContainText('Plus belum tersedia');
  await checkHover('plus', false);
  await page.route('**/api/v1/me', (route) =>
    route.fulfill({
      headers: { 'access-control-allow-origin': origin, 'access-control-allow-credentials': 'true' },
      json: { user: { ...user, plan: 'plus' } },
    }),
  );
  await page.goto('/pricing');
  await checkHover('plus', false);
});

test('Plus sandbox checks the checkout destination and skips upgrades for active subscribers', async ({
  page,
}) => {
  const respond = (json) => (route) =>
    route.fulfill({
      headers: { 'access-control-allow-origin': origin, 'access-control-allow-credentials': 'true' },
      json,
    });
  await page.route('**/api/v1/auth/options', respond({ billing: true }));
  await page.route('**/api/v1/billing/checkout', (route) =>
    route.request().method() === 'OPTIONS'
      ? route.fallback()
      : respond({ checkout_url: 'https://example.test' })(route),
  );
  await page.goto('/app/usage');
  const upgrade = page.getByRole('button', { name: 'Coba Plus (sandbox)' });
  await upgrade.click();
  await expect(page.getByText('Server tidak mengembalikan alamat pembayaran.')).toBeVisible();
  await page.route('**/api/v1/usage', respond({ ...usage, plan: 'plus', minutes_limit: 1500 }));
  await page.reload();
  await expect(page.locator('[data-plan="plus"]')).toContainText('Paket aktif');
  await expect(upgrade).toHaveCount(0);
});

test('glass actions keep neutral text on hover in both themes and open their destinations', async ({ page }) => {
  test.setTimeout(120000);
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto('/');
  const start = page.locator('.intro-actions .primary');
  const demo = page.locator('.intro-actions .secondary');
  const theme = page.getByRole('button', { name: 'Tema gelap' });
  for (const ink of ['rgb(250, 250, 250)', 'rgb(32, 32, 32)']) {
    const isDark = ink.startsWith('rgb(250');
    await start.hover();
    if (isDark) {
      await expect(start).toHaveCSS('color', 'rgb(0, 0, 0)');
      await expect(start).toHaveCSS('background-color', 'rgb(255, 255, 255)');
    }
    for (const action of [...(isDark ? [] : [start]), demo, page.locator('.public-actions .secondary'), theme]) {
      await action.hover();
      await expect(action).toHaveCSS('color', ink);
      await expect(action).toHaveCSS('backdrop-filter', /blur/);
      await expect(action).toHaveCSS('border-top-width', '1px');
      const fill = await action.evaluate((el) => getComputedStyle(el).backgroundColor);
      // Browsers serialize the mixed color as rgba, color(srgb) or oklab.
      const alpha = Number(fill.match(/[,/]\s*([.\d]+)\)$/)?.[1] ?? 1);
      expect(alpha, fill).toBeGreaterThan(0);
      expect(alpha, fill).toBeLessThan(1);
    }
    await theme.click();
  }
  await page.mouse.move(0, 0);
  await start.focus();
  await page.keyboard.press('Tab');
  await expect(demo).toBeFocused();
  await expect(demo).toHaveCSS('outline-style', 'solid');
  await demo.press('Enter');
  await expect(page).toHaveURL(/#demo$/);
  await expect(page.locator('#demo')).toBeInViewport();
  await page.evaluate(() => scrollTo({ top: 0, behavior: 'instant' }));
  await start.click();
  await expect(page).toHaveURL(/\/app$/, { timeout: 25000 });
});

test('landing uses Mira from the cast and shares the example task with the meeting notes', async ({
  page,
}) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto('/');
  const mira = page.locator('.friends img[src="/images/mira.webp"]');
  await expect(mira).toHaveCount(1);
  await expect(page.locator('.intro img')).toHaveCount(0);
  for (const selector of ['.public-header .wordmark', '.public-footer .wordmark']) {
    await expect(page.locator(selector + ' img')).toHaveAttribute('src', '/images/mira.webp');
  }
  const note = page.getByRole('button', { name: /Kirim proposal Lila/ });
  await note.focus();
  await page.keyboard.press('Space');
  await expect(note).toHaveAttribute('aria-pressed', 'true');
  const demo = page.locator('#demo');
  await demo.getByRole('button', { name: 'Catatan' }).click();
  const task = demo.getByRole('button', { name: /Lila · Kirim proposal/ });
  await expect(task).toHaveAttribute('aria-pressed', 'true');
  await task.click();
  await expect(note).toHaveAttribute('aria-pressed', 'false');
});

test('try the demo, inspect sources, search transcripts, complete tasks and export', async ({ page }) => {
  test.setTimeout(150000);
  await page.goto('/');
  await expect(page.locator('html')).toHaveClass(/dark/);
  await page.getByRole('link', { name: 'Coba demo' }).click();
  const demo = page.locator('#demo');
  const tab = (name) => demo.getByRole('button', { name, exact: true });
  await expect(demo.locator('.speech-row')).toHaveCount(4);
  await demo.locator('.incoming summary').click();
  await expect(demo.locator('blockquote')).toContainText('Rp50 juta');
  await demo.getByLabel('Sumber audio').selectOption('Unggah file');
  await expect(demo.locator('.source-line')).toContainText('Proposal.m4a');
  await tab('Kapan dikirim?').click();
  await demo.locator('.incoming summary').click();
  await expect(demo.locator('blockquote')).toContainText('Jumat');
  await tab('Tanya AI').click();
  const question = demo.getByLabel('Pertanyaan contoh', { exact: true });
  await expect(question).toBeFocused();
  await question.fill('Siapa yang bertugas?');
  await question.press('Enter');
  await expect(demo.locator('.incoming')).toContainText('Lila');
  await question.fill('Berapa luas kantor?');
  await question.press('Enter');
  await expect(demo.locator('.incoming')).toContainText('belum ada di contoh');
  await tab('Mira').click();
  await expect(demo.locator('.speech-row')).toHaveCount(1);
  await demo.getByLabel('Cari di contoh transkrip').fill('angka terakhir');
  await expect(demo.locator('.speech-row')).toContainText(['Lila']);
  await tab('Catatan').click();
  await demo.locator('.checklist button').first().click();
  await expect(demo.getByText('Tindak lanjut · 1 dari 2')).toBeVisible();
  const file = page.waitForEvent('download');
  await demo.getByText('Unduh contoh Markdown').click();
  expect((await file).suggestedFilename()).toEqual('contoh-recaps.md');
  await tab('Referensi').click();
  await tab('Penawaran.pdf').click();
  await expect(demo.locator('blockquote')).toContainText('Rp50 juta');
  await tab('Cek anggaran dengan AI').click();
  await expect(demo.locator('.incoming')).toContainText('Rp5 juta');
  await tab('Privat').click();
  await expect(demo.getByRole('link')).toHaveAttribute('href', '/app/private');
  await page.locator('.crew summary').first().click();
  await expect(page.locator('.crew details p').first()).toBeVisible();
  await page.locator('.questions summary').first().click();
  await expect(page.locator('.questions p').first()).toBeVisible();
  await page.setViewportSize({ width: 375, height: 800 });
  const toggle = page.getByRole('button', { name: 'Menu', exact: true });
  await toggle.click();
  await page.keyboard.press('Tab');
  await page.keyboard.press('Escape');
  await expect(toggle).toBeFocused();
});
test('filter, cancel deletion, ask, follow citation and keep the answer', async ({ page }) => {
  await page.goto('/app');
  await page.getByLabel('Cari rapat').fill('peluncuran');
  await expect(page.locator('.records li')).toHaveCount(1);
  const del = page.getByRole('button', { name: /Hapus rapat/ });
  await del.click();
  await page.keyboard.press('Escape');
  await expect(del).toBeFocused();
  await page.locator('.records').getByText(meeting.title).click();
  await page.getByRole('tab', { name: 'Tanya' }).click();
  await page.getByLabel('Pertanyaan', { exact: true }).fill('Kapan?');
  await page.getByRole('button', { name: 'Tanya', exact: true }).click();
  await page.locator('.ask article .suggestions button').click();
  await expect(page.getByRole('tab', { name: 'Transkrip' })).toHaveAttribute('aria-selected', 'true');
  await page.getByRole('searchbox').fill('Dina');
  await expect(
    page.getByRole('tabpanel', { name: 'Transkrip' }).getByText('Proposal dikirim hari Jumat.'),
  ).toBeVisible();
  await page.getByRole('tab', { name: 'Tanya' }).click();
  await expect(page.locator('.ask article')).toContainText('Jumat');
});
test('local notes survive reload without a session', async ({ page }) => {
  await page.route('**/api/v1/me', (r) => r.fulfill({ status: 401, json: {} }));
  await page.goto('/app/private');
  await page.getByText('Mulai dengan teks').click();
  await page.getByLabel('Tambah teks manual').fill('Tim memutuskan proposal dikirim Jumat.');
  await page.getByRole('button', { name: 'Tambah segmen' }).click();
  await page.getByText('Buat ringkasan lokal').click();
  await expect(page.getByRole('heading', { name: 'Ringkasan lokal' })).toBeVisible();
  await page.reload();
  await page
    .getByRole('button', { name: /1 segmen/ })
    .first()
    .click();
  await expect(page.getByText('Tim memutuskan proposal dikirim Jumat.')).toBeVisible();
});
test('consent, microphone, transcript and live Q&A', async ({ page }) => {
  await page.routeWebSocket(/\/ws\/live/, (ws) =>
    ws.onMessage((msg) => {
      if (typeof msg !== 'string') return;
      const { type } = JSON.parse(msg);
      if (type === 'start') ws.send(JSON.stringify({ type: 'final', ...transcript.segments[0] }));
      if (type === 'stop') ws.send(JSON.stringify({ type: 'closed' }));
    }),
  );
  await page.goto('/app/live');
  const start = page.getByRole('button', { name: 'Mulai merekam' });
  await expect(start).toBeDisabled();
  await page.getByRole('checkbox').check();
  await start.click();
  await expect(page.getByRole('log')).toContainText('Jumat', { timeout: 14000 });
  await page.getByLabel('Pertanyaan', { exact: true }).fill('Kapan?');
  const pending = page.waitForRequest((r) => r.url().endsWith('/ask') && r.method() === 'POST');
  await page.getByRole('button', { name: 'Tanya', exact: true }).click();
  expect((await pending).postDataJSON()).toMatchObject({ use_kb: true, mode: 'live' });
  await expect(page.locator('.ask article')).toContainText('Jumat');
  await page.getByRole('button', { name: 'Jeda', exact: true }).click();
  await page.getByRole('button', { name: 'Lanjut', exact: true }).click();
  await page.getByRole('button', { name: 'Selesai', exact: true }).click();
  await expect(page.getByText('Rekaman selesai')).toBeVisible();
});

test('LaserFlow moves from the hero to the demo edge and respects reduced motion', async ({ page }) => {
  test.setTimeout(100000);
  const errors = [];
  page.on('pageerror', (error) => errors.push(error.message));
  page.on('console', (message) => {
    if (message.type() === 'error') errors.push(message.text());
  });
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto('/');
  const stage = page.locator('.hero-stage');
  const laser = stage.locator('.hero-laser');
  const demo = page.locator('#demo');
  await expect(laser.locator('canvas')).toBeVisible({ timeout: 20000 });
  await expect(stage).toHaveAttribute('data-fallback', 'false');
  await expect(demo).toHaveCSS('animation-name', 'illuminate');
  await page.evaluate(() => document.fonts.ready);
  const firstColor = await laser.getAttribute('data-color');
  const axis = () => stage.evaluate((el) => parseFloat(el.style.getPropertyValue('--axis')));
  const frame = async () =>
    page.screenshot({
      clip: { x: Math.floor(await axis()) - 33, y: 190, width: 66, height: 215 },
    });
  const first = await frame();
  await expect.poll(async () => (await frame()).equals(first), { timeout: 20000 }).toBe(false);

  // Only the light beside the demo is in this crop, even with the intro scrolled away.
  await demo.evaluate((el) =>
    scrollTo({ top: el.getBoundingClientRect().top + scrollY - 90, behavior: 'instant' }),
  );
  const edge = await demo.boundingBox();
  const spill = () =>
    page.screenshot({
      clip: { x: Math.ceil(edge.x + edge.width) + 3, y: 120, width: 56, height: 198 },
    });
  const flow = await spill();
  await expect.poll(async () => (await spill()).equals(flow), { timeout: 25000 }).toBe(false);
  await page.evaluate(() => scrollTo({ top: 0, behavior: 'instant' }));
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await expect(demo).not.toHaveCSS('animation-name', 'illuminate');
  await expect
    .poll(
      async () => {
        const still = await frame();
        await page.waitForTimeout(250);
        return (await frame()).equals(still);
      },
      { timeout: 15000 },
    )
    .toBe(true);

  for (const width of [1440, 768, 390]) {
    await page.setViewportSize({ width, height: 900 });
    // A viewport resize can precede the next media-query layout pass in Chromium.
    const expectedWidth = Math.min(1182, width * (width < 768 ? 0.92 : 0.77));
    await expect.poll(async () => (await demo.boundingBox()).width).toBeCloseTo(expectedWidth, 0);
    const box = await demo.boundingBox();
    await expect.poll(axis).toBeCloseTo(box.x + box.width - Math.min(150, box.width * 0.13), 0);
    const title = page.locator('.intro h1');
    await expect(title).toHaveCSS('text-align', 'center');
    await expect(title).toHaveCSS('font-family', /Figtree/);
    const start = await page.locator('.intro-actions .primary').boundingBox();
    const end = await page.locator('.intro-actions .secondary').boundingBox();
    expect(Math.abs(start.x + end.x + end.width - width)).toBeLessThan(2);
    expect(
      await page.locator('.demo-window').evaluate((el) => el.scrollHeight - el.clientHeight),
    ).toBeLessThanOrEqual(1);
  }
  await page.reload();
  await expect(laser).toHaveAttribute('data-color', /^#[a-f0-9]{6}$/i, { timeout: 15000 });
  await expect(laser).not.toHaveAttribute('data-color', firstColor);
  expect(errors).toEqual([]);
});

test('laser falls back to CSS when the GPU context is unavailable', async ({ page }) => {
  await page.addInitScript(() => {
    const getContext = HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext = function (type, ...args) {
      return type === 'webgl2' ? null : getContext.call(this, type, ...args);
    };
  });
  await page.goto('/');
  await expect(page.locator('.hero-stage')).toHaveAttribute('data-fallback', 'true');
  await page.getByRole('link', { name: 'Coba demo' }).click();
  await expect(page.locator('.demo-window')).toBeInViewport();
});

test('scroll reverses the storage illustration and respects reduced motion', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 840 });
  await page.goto('/');
  const scene = page.locator('.intro');
  const modes = page.locator('.modes');
  await expect(scene).toBeVisible();
  await page.evaluate(() => document.fonts.ready);
  const travel = () => scene.evaluate((el) => Number(getComputedStyle(el).getPropertyValue('--travel')));
  const jump = (locator, offset) =>
    locator.evaluate((el, top) => {
      scrollTo({ top: scrollY + el.getBoundingClientRect().top - top, behavior: 'instant' });
    }, offset);
  await jump(scene, -80);
  await expect.poll(travel).toBeGreaterThan(0.25);
  await jump(modes, 240);
  await expect(modes).toHaveAttribute('data-active', 'cloud');
  await jump(modes.locator('article').last(), 230);
  await expect(modes).toHaveAttribute('data-active', 'local');
  await jump(modes, 240);
  await expect(modes).toHaveAttribute('data-active', 'cloud');
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await jump(scene, -80);
  await expect.poll(travel).toBe(0);
});

test('team cards reveal from opposite sides and keep details accessible', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 840 });
  await page.goto('/');
  await page.evaluate(() => document.fonts.ready);
  const card = page.locator('.crew article').first();
  const second = page.locator('.crew article').nth(1);
  const motion = () => card.evaluate((el) => Number(el.style.getPropertyValue('--reveal')));
  const y = (offset) =>
    card.evaluate((el, top) => {
      scrollTo({ top: scrollY + el.getBoundingClientRect().top - top, behavior: 'instant' });
    }, offset);
  await y(710);
  await expect.poll(motion, { timeout: 15000 }).toBeGreaterThan(0.3);
  const initial = await motion();
  expect(initial).toBeLessThan(0.85);
  await expect(card.locator('.case-sheet')).not.toHaveCSS('clip-path', 'none');
  const firstEdge = await card.evaluate((el) => getComputedStyle(el).getPropertyValue('--from-right'));
  const secondEdge = await second.evaluate((el) => getComputedStyle(el).getPropertyValue('--from-right'));
  expect(firstEdge).not.toBe(secondEdge);
  await y(420);
  await expect.poll(motion, { timeout: 15000 }).toBe(1);
  await y(710);
  await expect.poll(motion, { timeout: 15000 }).toBeCloseTo(initial, 2);
  await card.locator('summary').evaluate((el) => el.focus({ preventScroll: true }));
  await expect(card.locator('.case-sheet')).toHaveCSS('clip-path', 'none');
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await expect.poll(() => card.evaluate((el) => el.style.getPropertyValue('--reveal'))).toBe('');
});

test('the centered quota ticket opens from its hinge on desktop and mobile', async ({ page }) => {
  await page.goto('/');
  await page.evaluate(() => document.fonts.ready);
  const plan = page.locator('#paket');
  const ticket = plan.locator('.ticket');
  const main = plan.locator('.ticket-main');
  const cta = plan.getByRole('link', { name: 'Buat akun gratis' });
  const open = () => ticket.evaluate((el) => Number(getComputedStyle(el).getPropertyValue('--ticket-open')));
  const y = (offset) =>
    plan.evaluate((el, top) => {
      scrollTo({ top: scrollY + el.getBoundingClientRect().top - top, behavior: 'instant' });
    }, offset);
  for (const width of [1280, 390]) {
    await page.setViewportSize({ width, height: 840 });
    await y(650);
    await expect.poll(open).toBe(0);
    const closed = await main.boundingBox();
    expect(closed.x + closed.width / 2).toBeCloseTo(width / 2, 0);
    await expect(main).toContainText('300 menit');
    await expect(cta).toHaveCSS('opacity', '0');
    await y(365);
    await expect.poll(open).toBeGreaterThan(0.6);
    expect(await open()).toBeLessThan(0.9);
    await y(210);
    await expect.poll(open).toBe(1);
    const unfolded = await ticket.boundingBox();
    expect(unfolded.x + unfolded.width / 2).toBeCloseTo(width / 2, 0);
    await expect(cta).toHaveCSS('opacity', '1');
    await y(650);
    await expect.poll(open).toBe(0);
  }
  await cta.evaluate((el) => el.focus({ preventScroll: true }));
  await expect.poll(open).toBe(1);
  await expect(cta).toHaveCSS('opacity', '1');
  await cta.blur();
  await expect.poll(open).toBe(0);
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await expect.poll(open).toBe(1);
});

test('workspace saves retention and opens all settings views', async ({ page }) => {
  await page.goto('/app/settings');
  await page.getByRole('button', { name: 'Penyimpanan' }).click();
  const request = page.waitForRequest((r) => r.url().endsWith('/me') && r.method() === 'PATCH');
  await page.getByLabel('Retensi transkrip').selectOption('never');
  expect((await request).postDataJSON()).toEqual({ clear_transcript_retention: true });
  for (const label of ['Ekstensi', 'Data saya', 'Akun']) {
    const btn = page.getByRole('button', { name: label, exact: true });
    await btn.click();
    await expect(btn).toHaveAttribute('aria-pressed', 'true');
    if (label === 'Data saya') {
      const section = page.getByRole('region', { name: 'Hapus akun', exact: true });
      await expect(section.getByRole('heading')).toHaveCSS('color', 'rgb(255, 255, 255)');
      await expect(section.locator('p')).toHaveCSS('color', 'rgb(255, 83, 69)');
      await section.getByRole('button').click();
      await expect(page.getByRole('dialog').locator('.removal-warning')).toHaveCSS('color', 'rgb(255, 83, 69)');
      await page.getByRole('button', { name: 'Batal' }).click();
    }
  }
});
test('upload reveals the form after validation and preserves edits when replacing a file', async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/app/new');
  await expect(page.locator('.upload-form.panel')).toHaveCount(0);
  const pick = (name) =>
    page.locator('input[type=file]').setInputFiles({
      name,
      mimeType: 'audio/mpeg',
      buffer: Buffer.from('fake'),
    });
  const title = page.getByLabel('Judul rapat');
  const choose = page.getByRole('button', { name: 'Pilih file audio atau video' });
  await expect(choose).toBeVisible();
  const cast = choose.locator('.guide-cast img');
  await expect(cast).toHaveCount(3);
  const boxes = await cast.evaluateAll((imgs) =>
    imgs.map((img) => {
      const { top, left, right } = img.getBoundingClientRect();
      return { top, left, right };
    }),
  );
  expect(new Set(boxes.map((box) => box.top)).size).toBe(1);
  expect(boxes[0].right).toBeLessThanOrEqual(boxes[1].left);
  expect(boxes[1].right).toBeLessThanOrEqual(boxes[2].left);
  expect(await cast.evaluateAll((imgs) => imgs.map((i) => i.getAttribute('src')))).toEqual([
    '/images/mira.webp',
    '/images/bima.webp',
    '/images/oka.webp',
  ]);
  await expect(title).toHaveCount(0);
  await pick('Surat.txt');
  await expect(page.getByText(/Format file ini belum didukung/)).toBeVisible();
  await expect(title).toHaveCount(0);
  await pick('Pertama.mp3');
  await expect(title).toHaveValue('Pertama');
  await pick('Kedua.mp3');
  await expect(title).toHaveValue('Kedua');
  await title.fill('Rapat anggaran');
  await pick('Berkas.pdf');
  await expect(page.getByRole('button', { name: 'Unggah dan proses' })).toHaveCount(0);
  await pick('Diskusi anggaran tahunan bersama tim perencanaan dan keuangan.mp3');
  await expect(title).toHaveValue('Rapat anggaran');
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await page.getByRole('button', { name: 'Hapus pilihan file' }).click();
  await expect(choose).toBeVisible();
  await expect(title).toHaveCount(0);
});
test('upload by file extension and open completed meeting', async ({ page }) => {
  await page.goto('/app/new');
  await page
    .locator('input[type=file]')
    .setInputFiles({ name: 'Tim.m4a', mimeType: 'audio/x-m4a', buffer: Buffer.from('fake') });
  const request = page.waitForRequest((r) => r.url().endsWith('/upload-url') && r.method() === 'POST');
  await page.getByRole('button', { name: 'Unggah dan proses' }).click();
  expect((await request).postDataJSON()).toMatchObject({ content_type: 'audio/mp4' });
  await page.getByText('Buka rapat', { exact: true }).click();
  await expect(page).toHaveURL(/\/app\/m\/demo$/, { timeout: 25000 });
  await expect(page.getByRole('tab', { name: 'Transkrip' })).toBeVisible();
});
test('reference note, Markdown and context', async ({ page }) => {
  await page.goto('/app/kb');
  const upload = page.waitForRequest(
    (r) => r.url().endsWith('/documents/upload-url') && r.method() === 'POST',
  );
  await page.locator('input[type=file]').setInputFiles({
    name: 'Info.md',
    mimeType: 'application/octet-stream',
    buffer: Buffer.from('# Info'),
  });
  expect((await upload).postDataJSON()).toMatchObject({ content_type: 'text/markdown' });
  await expect(page.getByText('“Info.md” siap digunakan.')).toBeVisible();
  await expect(page.locator('.records li').filter({ hasText: 'Info.md' })).toContainText('Diindeks');
  await page.getByRole('button', { name: 'Catatan', exact: true }).click();
  await page.getByLabel('Judul catatan').fill('Alur');
  await page.getByLabel('Isi catatan').fill('Bahas anggaran pada hari Senin');
  await page.getByRole('button', { name: 'Simpan catatan' }).click();
  await expect(page.getByText(/Catatan tersimpan/)).toBeVisible();
  await page.getByRole('button', { name: 'Profil', exact: true }).click();
  await expect(page.getByLabel('Tentang kamu')).toHaveValue('Product design');
});
test('onboarding switches recording mode', async ({ page }) => {
  await page.goto('/onboarding');
  await page.getByLabel('Tatap muka').check();
  await page.getByText('Lanjut', { exact: true }).click();
  await page.getByLabel(/^Privat/).check();
  await page.getByText('Lanjut', { exact: true }).click();
  const request = page.waitForRequest((r) => r.url().endsWith('/me') && r.method() === 'PATCH');
  await page.getByRole('button', { name: 'Lewati', exact: true }).click();
  expect((await request).postDataJSON()).toMatchObject({ default_mode: 'private' });
  await expect(page).toHaveURL(/\/app$/);
});

test.describe('installed web app', () => {
  test.use({ serviceWorkers: 'allow' });
  test('private notes and the fallback document work offline', async ({ page, context }) => {
    await page.goto('/app/private');
    await page.waitForFunction(() => navigator.serviceWorker.controller !== null, null, {
      timeout: 20000,
    });
    await page.reload({ waitUntil: 'networkidle' });
    await page.getByRole('button', { name: 'Mulai dengan teks' }).click();
    await page.getByLabel('Tambah teks manual').fill('Catatan tanpa koneksi.');
    await page.getByRole('button', { name: 'Tambah segmen' }).click();
    await page
      .getByRole('button', { name: /1 segmen/ })
      .first()
      .waitFor();
    const cached = await page.evaluate(async () => {
      const names = await caches.keys();
      const urls = [];
      for (const name of names) {
        for (const key of await (await caches.open(name)).keys()) urls.push(key.url);
      }
      return { names, urls };
    });
    expect(cached.names).not.toContain('recaps-share');
    expect(cached.urls.some((url) => /\/api\/|\/shared-audio|\/app\/m\//.test(url))).toBe(false);
    await context.setOffline(true);
    await page.reload();
    await page
      .getByRole('button', { name: /1 segmen/ })
      .first()
      .click();
    await expect(page.getByText('Catatan tanpa koneksi.')).toBeVisible();
    await page.goto('/unknown-offline');
    await expect(page.getByRole('heading', { name: 'Koneksi terputus' })).toBeVisible();
  });
});
