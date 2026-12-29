import { copyFileSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { defineConfig, loadEnv, type Plugin } from 'vite';

/**
 * Host API di manifest.json (public/) adalah placeholder
 * https://api.recaps.example/* sesuai brief Bagian 11.2.
 * Saat build, set VITE_API_BASE=https://api.domainmu.example untuk
 * mengganti host_permission API di dist/manifest.json secara otomatis,
 * mis. `VITE_API_BASE=https://api.recaps.id npm run build`.
 * Kode extension juga memakai VITE_API_BASE sebagai API base bawaan
 * (tetap bisa ditimpa pengguna di halaman Opsi).
 */
function manifestApiHostPlugin(apiBase: string | undefined): Plugin {
  return {
    name: 'recaps-manifest-api-host',
    apply: 'build',
    closeBundle() {
      const licenses = resolve(__dirname, 'dist/licenses');
      mkdirSync(licenses, { recursive: true });
      copyFileSync(
        resolve(__dirname, 'node_modules/@fontsource-variable/inter/LICENSE'),
        resolve(licenses, 'Inter-OFL.txt'),
      );
      if (!apiBase) return;
      let origin: string;
      try {
        origin = new URL(apiBase).origin;
      } catch {
        throw new Error(`VITE_API_BASE bukan URL valid: ${apiBase}`);
      }
      const manifestPath = resolve(__dirname, 'dist/manifest.json');
      const manifest = JSON.parse(readFileSync(manifestPath, 'utf8')) as {
        host_permissions: string[];
      };
      manifest.host_permissions = manifest.host_permissions.map((h) =>
        h === 'https://api.recaps.example/*' ? `${origin}/*` : h,
      );
      writeFileSync(manifestPath, JSON.stringify(manifest, null, 2) + '\n');
    },
  };
}

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '');
  return {
    plugins: [manifestApiHostPlugin(env.VITE_API_BASE)],
    build: {
      outDir: 'dist',
      emptyOutDir: true,
      sourcemap: false,
      rollupOptions: {
        input: {
          background: resolve(__dirname, 'src/background.ts'),
          sidepanel: resolve(__dirname, 'sidepanel.html'),
          options: resolve(__dirname, 'options.html'),
          offscreen: resolve(__dirname, 'offscreen.html'),
        },
        output: {
          entryFileNames: '[name].js',
          chunkFileNames: 'chunks/[name]-[hash].js',
          assetFileNames: 'assets/[name]-[hash][extname]',
        },
      },
    },
  };
});
