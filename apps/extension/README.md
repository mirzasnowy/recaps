# Recaps Chrome Extension (Manifest V3)

The Recaps side panel records meeting tab audio and optionally the microphone,
displays live transcripts, and lets users ask questions during the call.
Section 11 of the technical brief describes the service worker
(`src/background.ts`), the offscreen document (`src/offscreen.ts`, which
holds the MediaStream, AudioContext, and WebSocket), the side panel
(`sidepanel.html`), and the options page (`options.html`).

## Build and install for development

```bash
cd apps/extension
npm ci            # Or npm install.
npm run build     # Typecheck and build to dist/.
```

Open `chrome://extensions`, enable **Developer mode**, select **Load unpacked**,
and choose `apps/extension/dist`.

## API base URL and host permissions

The manifest uses `https://api.recaps.example/*` as its placeholder.
Build with your API's actual domain.

```bash
VITE_API_BASE=https://api.your-domain.example npm run build
```

The Vite plugin updates the host permission in `dist/manifest.json` and sets
the default API base URL. Users can override it on the options page. Chrome
requires the permission to match the actual API origin.

## Use the extension

1. In Recaps web Settings, create an extension token and copy it.
2. Open extension Options from the icon or the side panel. Paste the token,
   grant microphone access if needed, and save.
3. Open a Meet, Zoom web, or Teams web tab. Click the Recaps icon to open the
   panel. Notify participants, obtain their consent, confirm it in the panel,
   and start recording. The API requires a confirmation for each new meeting.
4. Meeting detection shows a `REC?` badge and options to record, dismiss, or
   stop prompting for the site. Detection never starts capture. The panel
   displays a timer and recording indicator when capture is active.

Use the browser versions of Zoom or Teams to capture tab audio.

## API contracts

- Send `Authorization: Bearer <token>` with API requests.
- Create the meeting with `POST /api/v1/meetings` and
  `{title, source:"live", language:"auto", use_kb:true}`.
- Record the user's confirmation with `POST /api/v1/consents` and
  `{meeting_id, kind:"recording_notice", version:"1"}` before requesting a ticket.
- Request `{ticket, ws_url}` from `POST /api/v1/live/ws-ticket` with `{meeting_id}`.
- The WebSocket uses a JSON `start` message, PCM s16le audio frames at
  16 kHz mono (about 100 ms), and `pause`, `resume`, `stop`, and `ping` controls.
  The client receives `ready`, `partial`, `final`, `warning`, `error`, and `closed`.
- Ask via `POST /api/v1/meetings/{id}/ask` and read `token`, `citations`, `done`,
  and `error` events over SSE.

The build copies the Mira icons from `public/icons/` and includes the font
license under `dist/licenses/`.
