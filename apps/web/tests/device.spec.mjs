import { test, expect } from '@playwright/test';

test.use({
  baseURL: process.env.WEB_ORIGIN || 'http://127.0.0.1:3210',
  serviceWorkers: 'block',
  launchOptions: { channel: process.env.BROWSER_CHANNEL || undefined },
});
test.setTimeout(100000);

test('guest can work without the API, confirm one provider and keep keys out of storage', async ({page})=>{
  await page.route('**/api/v1/**',route=>route.abort());
  const calls=[];
  await page.route('https://my-provider.example/v1/**', route=>{
    const req=route.request();
    const headers={'access-control-allow-origin':'*','access-control-allow-headers':'authorization,content-type','access-control-allow-methods':'OPTIONS,POST,GET'};
    if(req.method()==='OPTIONS')return route.fulfill({status:204,headers});
    calls.push(req);
    return route.fulfill({headers,json:{choices:[{message:{content:'Poin rapat tersimpan.'}}]}});
  });
  await page.goto('/app');
  await expect(page.locator('.meeting-action')).toHaveCount(3);
  await page.getByText('Mulai dengan teks',{exact:true}).click();
  await page.locator('#manual-segment').fill('Rapat membahas pesanan.');
  await page.getByRole('button',{name:'Tambah segmen'}).click();
  await expect(page.getByText(/1 segmen/).first()).toBeVisible();
  await page.getByRole('link',{name:'Pengaturan Mode Privat',exact:true}).click();
  const form=page.locator('.provider-editor').last();
  await form.locator('select').selectOption('custom');
  await form.getByLabel('Alamat dasar API').fill('https://my-provider.example/v1');
  await form.getByLabel('Model',{exact:true}).fill('test-model');
  await form.getByLabel(/Kunci API/).fill('test-only-value');
  await page.getByRole('link',{name:'Kembali ke Mode Privat'}).click();
  await page.getByRole('button',{name:'Buat ringkasan',exact:true}).click();
  await expect(page.getByRole('dialog')).toContainText('my-provider.example');
  expect(calls).toHaveLength(0);
  await page.getByRole('button',{name:'Kirim dan proses'}).click();
  await expect(page.getByText('Poin rapat tersimpan.')).toBeVisible();
  expect(calls).toHaveLength(1);
  expect(calls[0].postDataJSON().model).toBe('test-model');
  expect(calls[0].headers().authorization).toBe('Bearer test-only-value');
  expect(await page.evaluate(()=>JSON.stringify([localStorage,sessionStorage]))).not.toContain('test-only-value');
  await page.goto('/app');
  await page.locator('.records a').first().click();
  await expect(page.getByText('Poin rapat tersimpan.')).toBeVisible();
  await page.getByRole('link',{name:'Pengaturan Mode Privat',exact:true}).click();
  await expect(page.locator('#ai input[type=password]')).toHaveValue('');
});
