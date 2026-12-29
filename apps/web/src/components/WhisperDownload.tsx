'use client';
import React from 'react';
import { Download } from 'lucide-react';
import { canUseWhisper, downloadWhisper, hasWhisperWeights, installed, removeWhisper, type WhisperSize } from '@/lib/browser-whisper';
import { btnSecondary } from './ui';

export function WhisperDownload({
  onReady, size = 'tiny',
}: { onReady?: () => void; size?: WhisperSize }) {
  const [state, setState] = React.useState<'check' | 'idle' | 'loading' | 'ready' | 'unsupported' | 'error'>(
    'check',
  );
  const [updating, setUpdating] = React.useState(false);
  const [percent, setPercent] = React.useState(0);
  const active = React.useRef<AbortController | null>(null);
  React.useEffect(() => {
    let here = true;
    if (!canUseWhisper()) setState('unsupported');
    else
      installed(size)
        .then(async (ok) => {
          const update = !ok && await hasWhisperWeights(size);
          if (here) setUpdating(update);
          if (here) setState(ok ? 'ready' : 'idle');
        })
        .catch(() => setState('unsupported'));
    return () => {
      here = false;
      active.current?.abort();
    };
  }, [size]);
  async function install() {
    const job = new AbortController();
    active.current = job;
    setPercent(0);
    setState('loading');
    try {
      await downloadWhisper(job.signal, setPercent, size);
      if (job.signal.aborted) return;
      setState('ready');
      onReady?.();
    } catch {
      setState(job.signal.aborted ? 'idle' : 'error');
    } finally {
      active.current = null;
    }
  }
  return (
    <div className="stack model-install">
      {!onReady && size === 'tiny' && <p className="hint">Audio tetap lokal. Untuk rapat panjang, disarankan memakai laptop.</p>}
      {state === 'unsupported' ? (
        <p role="alert">
          Browser ini tidak mendukung Whisper lokal. Coba browser terbaru di laptop atau tambahkan teks
          sendiri.
        </p>
      ) : state === 'check' ? (
        <p role="status">Memeriksa model…</p>
      ) : state === 'ready' ? (
        <div className="spread">
          <strong role="status">{size === 'base' ? 'Base siap offline' : 'Siap digunakan offline'}</strong>
          <button
            type="button"
            className="text-action"
            onClick={async () => {
              try {
                await removeWhisper(size);
                setUpdating(false);
                setState('idle');
              } catch {
                setState('error');
              }
            }}
          >
            {size === 'base' ? 'Hapus Whisper Base' : 'Hapus model'}
          </button>
        </div>
      ) : state === 'loading' ? (
        <div>
          <progress className="w-full" max={100} value={percent} aria-label="Unduhan Whisper" />
          <div className="spread">
            <span role="status">Mengunduh model… {percent}%</span>
            <button type="button" className="text-action" onClick={() => active.current?.abort()}>
              Batalkan
            </button>
          </div>
        </div>
      ) : (
        <>
          {state === 'error' && (
            <p role="alert">Model belum siap. Periksa koneksi dan ruang di perangkat, lalu coba lagi.</p>
          )}
          <div className="row">
            <button type="button" className={btnSecondary} onClick={install}>
              <Download />
              {updating ? 'Perbarui Whisper (12 MB)' : size === 'base'
                ? 'Unduh Whisper Base (93 MB)' : 'Unduh model Whisper (56 MB)'}
            </button>
            {!onReady && <small className="hint">Model dari Hugging Face.</small>}
          </div>
        </>
      )}
    </div>
  );
}
