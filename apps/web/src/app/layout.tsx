import type { Metadata, Viewport } from 'next';
import Providers from './providers';
import { VerificationGate } from '@/components/VerificationGate';
import { ServiceWorkerRegister } from '@/components/chrome';
import { OnlineIndicator } from '@/components/pwa';
import '@fontsource-variable/inter/index.css';
import './globals.css';

export const metadata: Metadata = {
  title: { default: 'Recaps — Asisten rapat real-time', template: '%s · Recaps' },
  description:
    'Ikuti transkrip langsung, tanya AI dengan rujukan dokumen, dan baca ringkasan rapat dalam bahasa Indonesia.',
  manifest: '/manifest.webmanifest',
  applicationName: 'Recaps',
  icons: {
    icon: [
      { url: '/icons/icon-192.png', sizes: '192x192', type: 'image/png' },
      { url: '/icon.svg', type: 'image/svg+xml' },
    ],
    apple: [{ url: '/apple-touch-icon.png', sizes: '180x180', type: 'image/png' }],
  },
  appleWebApp: { capable: true, title: 'Recaps', statusBarStyle: 'default' },
  formatDetection: { telephone: false },
};

export const viewport: Viewport = {
  width: 'device-width',
  initialScale: 1,
  viewportFit: 'cover',
  themeColor: '#191919',
};

const themeScript = `(function(){var d=true;try{d=localStorage.getItem('recaps-theme')!=='light'}catch(e){}document.documentElement.classList.toggle('dark',d)})();`;

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="id" data-scroll-behavior="smooth" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeScript }} />
      </head>
      <body className="min-h-screen font-sans">
        <a href="#konten" className="skip">
          Lewati ke konten
        </a>
        <Providers>
          <OnlineIndicator />
          <VerificationGate>{children}</VerificationGate>
        </Providers>
        <ServiceWorkerRegister />
      </body>
    </html>
  );
}
