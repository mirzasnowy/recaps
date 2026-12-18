/** Pesan antar komponen extension (background / offscreen / side panel).
 * State rekaman TIDAK disimpan di variabel service worker (bisa dimatikan
 * Chrome kapan saja, brief 11.6) — state sesi ada di chrome.storage.session. */

export interface RecordingState {
  recording: boolean;
  tabId: number | null;
  meetingId: string | null;
  startedAt: number | null;
  /** true bila dimulai otomatis per-domain: banner tak bisa disembunyikan. */
  autoStarted: boolean;
  domain: string | null;
}

export interface DetectedMeeting {
  tabId: number;
  domain: string;
  url: string;
  detectedAt: number;
}

export type WsServerEvent =
  | { type: 'ready' }
  | { type: 'partial'; text: string }
  | { type: 'final'; idx: number; start_ms: number; end_ms: number; text: string }
  | { type: 'warning'; code: string; lag_ms?: number }
  | { type: 'error'; code: string; message?: string }
  | { type: 'closed'; reason: string };

export type ExtMessage =
  | {
      type: 'START_CAPTURE';
      tabId: number;
      meetingId: string;
      ticket: string;
      wsUrl: string;
      includeMic: boolean;
      autoStarted?: boolean;
      domain?: string | null;
    }
  | { type: 'STOP_CAPTURE' }
  | { type: 'PAUSE_CAPTURE' }
  | { type: 'RESUME_CAPTURE' }
  | {
      target: 'offscreen';
      type: 'BEGIN';
      streamId: string;
      meetingId: string;
      ticket: string;
      wsUrl: string;
      includeMic: boolean;
    }
  | { target: 'offscreen'; type: 'END' }
  | { target: 'offscreen'; type: 'PAUSE' }
  | { target: 'offscreen'; type: 'RESUME' }
  | { target: 'sidepanel'; type: 'WS_EVENT'; event: WsServerEvent }
  | { target: 'sidepanel'; type: 'CAPTURE_STATUS'; status: string; detail?: string };

export async function getRecordingState(): Promise<RecordingState> {
  const raw = await chrome.storage.session.get('recording');
  return (
    (raw.recording as RecordingState | undefined) ?? {
      recording: false,
      tabId: null,
      meetingId: null,
      startedAt: null,
      autoStarted: false,
      domain: null,
    }
  );
}

export async function setRecordingState(state: RecordingState): Promise<void> {
  await chrome.storage.session.set({ recording: state });
}
