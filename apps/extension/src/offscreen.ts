/** Dokumen offscreen: satu-satunya tempat yang memegang MediaStream,
 * AudioContext, dan WebSocket berumur panjang (brief 11.1, 11.3).
 * Protokol WS sesuai brief 10.1: start JSON, biner PCM s16le 16 kHz
 * mono ~100 ms, kontrol pause/resume/stop/ping; terima
 * ready/partial/final/warning/error/closed. */
import type { ExtMessage, WsServerEvent } from './messages';

interface Session {
  meetingId: string;
  ws: WebSocket;
  ctx: AudioContext;
  streams: MediaStream[];
  pingTimer: number;
  paused: boolean;
  stopping: boolean;
}

let session: Session | null = null;

function notifySidePanel(status: string, detail?: string): void {
  const msg: ExtMessage = { target: 'sidepanel', type: 'CAPTURE_STATUS', status, detail };
  chrome.runtime.sendMessage(msg).catch(() => undefined);
}

function forwardEvent(event: WsServerEvent): void {
  const msg: ExtMessage = { target: 'sidepanel', type: 'WS_EVENT', event };
  chrome.runtime.sendMessage(msg).catch(() => undefined);
}

async function teardown(sendStop: boolean): Promise<void> {
  const s = session;
  if (!s) return;
  session = null;
  window.clearInterval(s.pingTimer);
  if (sendStop && s.ws.readyState === WebSocket.OPEN) {
    s.stopping = true;
    s.ws.send(JSON.stringify({ type: 'stop' }));
    // Beri server kesempatan mengirim final terakhir + closed.
    await new Promise((resolve) => window.setTimeout(resolve, 1500));
  }
  try {
    s.ws.close();
  } catch {
    /* sudah tertutup */
  }
  for (const stream of s.streams) for (const track of stream.getTracks()) track.stop();
  await s.ctx.close().catch(() => undefined);
  const ended: ExtMessage = { type: 'CAPTURE_ENDED', meetingId: s.meetingId };
  await chrome.runtime.sendMessage(ended).catch(() => undefined);
  notifySidePanel('stopped');
}

async function begin(
  msg: Extract<ExtMessage, { target: 'offscreen'; type: 'BEGIN' }>,
): Promise<void> {
  if (session) throw new Error('Sudah ada rekaman berjalan.');

  const tabStream = await navigator.mediaDevices.getUserMedia({
    audio: {
      mandatory: { chromeMediaSource: 'tab', chromeMediaSourceId: msg.streamId },
    },
  } as unknown as MediaStreamConstraints);

  const streams: MediaStream[] = [tabStream];
  let micStream: MediaStream | null = null;
  if (msg.includeMic) {
    try {
      // Izin mikrofon harus sudah diberikan lewat halaman Opsi (brief 11.6);
      // dokumen offscreen tidak bisa menampilkan dialog izin.
      micStream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true },
      });
      streams.push(micStream);
    } catch {
      notifySidePanel(
        'mic_unavailable',
        'Mikrofon tidak tersedia/izin belum diberikan; lanjut dengan audio tab saja.',
      );
    }
  }

  let ctx: AudioContext | undefined;
  try {
    ctx = new AudioContext({ sampleRate: 16000 });
    await ctx.audioWorklet.addModule(chrome.runtime.getURL('pcm-worklet.js'));
    const mix = ctx.createGain();
    const tabSource = ctx.createMediaStreamSource(tabStream);
    tabSource.connect(mix);
    // PENTING: tab yang ditangkap menjadi senyap bagi pengguna kecuali
    // audionya diteruskan lagi ke destination (brief 11.3/11.6).
    tabSource.connect(ctx.destination);
    if (micStream) ctx.createMediaStreamSource(micStream).connect(mix);
    const node = new AudioWorkletNode(ctx, 'pcm-worklet');
    mix.connect(node);
    // Node worklet TIDAK disambungkan ke destination agar tidak menggema.

    const ws = new WebSocket(msg.wsUrl);
    ws.binaryType = 'arraybuffer';
    const current: Session = {
      meetingId: msg.meetingId,
      ws,
      ctx,
      streams,
      pingTimer: 0,
      paused: false,
      stopping: false,
    };
    session = current;

    node.port.onmessage = (e: MessageEvent<ArrayBuffer>) => {
      if (current.paused) return;
      if (ws.readyState === WebSocket.OPEN) ws.send(e.data);
    };

    ws.onopen = () => {
      ws.send(
        JSON.stringify({
          type: 'start',
          meeting_id: msg.meetingId,
          language: 'auto',
          sample_rate: 16000,
          encoding: 'pcm_s16le',
          channels: 1,
        }),
      );
      notifySidePanel('connected');
    };
    ws.onmessage = (e: MessageEvent<string>) => {
      try {
        forwardEvent(JSON.parse(e.data) as WsServerEvent);
      } catch {
        /* pesan bukan JSON: abaikan */
      }
    };
    ws.onerror = () => notifySidePanel('ws_error', 'Koneksi WebSocket bermasalah.');
    ws.onclose = (e: CloseEvent) => {
      if (session === current && !current.stopping) {
        notifySidePanel('ws_closed', `Koneksi tertutup (kode ${e.code}).`);
        void teardown(false);
      }
    };

    current.pingTimer = window.setInterval(() => {
      if (ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: 'ping' }));
    }, 20000);

    // Track audio tab berakhir (tab ditutup / capture dihentikan Chrome):
    // hentikan sesi dengan rapi.
    for (const track of tabStream.getAudioTracks()) {
      track.onended = () => {
        if (session === current) void teardown(true);
      };
    }
  } catch (error) {
    for (const stream of streams) for (const track of stream.getTracks()) track.stop();
    await ctx?.close().catch(() => undefined);
    throw error;
  }
}

chrome.runtime.onMessage.addListener((msg: ExtMessage, sender, sendResponse) => {
  if (sender.id !== chrome.runtime.id || !('target' in msg) || msg.target !== 'offscreen') return;
  if (msg.type === 'BEGIN') {
    begin(msg)
      .then(() => sendResponse({ ok: true }))
      .catch(() => sendResponse({ ok: false, error: 'Tidak bisa mengakses audio tab.' }));
    return true;
  } else if (msg.type === 'END') {
    teardown(true)
      .then(() => sendResponse({ ok: true }))
      .catch(() => sendResponse({ ok: false }));
    return true;
  } else if (msg.type === 'PAUSE' && session) {
    session.paused = true;
    if (session.ws.readyState === WebSocket.OPEN)
      session.ws.send(JSON.stringify({ type: 'pause' }));
    notifySidePanel('paused');
    sendResponse({ ok: true });
  } else if (msg.type === 'RESUME' && session) {
    session.paused = false;
    if (session.ws.readyState === WebSocket.OPEN)
      session.ws.send(JSON.stringify({ type: 'resume' }));
    notifySidePanel('resumed');
    sendResponse({ ok: true });
  }
  return false;
});
