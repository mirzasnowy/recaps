import { apiUrl } from './api';

let nextReport = 0;

// Report a fixed category only. Never pass the error object or meeting URL.
export function reportFailure(kind: 'render' | 'runtime' | 'promise') {
  if (
    process.env.NODE_ENV !== 'production' ||
    location.pathname.startsWith('/app/private') ||
    location.pathname === '/app/settings' ||
    !navigator.onLine ||
    Date.now() < nextReport
  ) return;
  nextReport = Date.now() + 60_000;
  void fetch(apiUrl('/client-errors/' + kind), {
    method: 'POST',
    credentials: 'omit',
    referrerPolicy: 'no-referrer',
    cache: 'no-store',
  }).catch(() => {});
}
