# Recaps implementation plan

## Resume here

**24 December 2026** · Community screens implemented on `feat/community-screens`.
Track [issue #20](https://github.com/mirzasnowy/recaps/issues/20) and
[PR #21](https://github.com/mirzasnowy/recaps/pull/21) for review and CI.
The deployment workflow is separate. This milestone covers local use and
verification, with the remaining production work listed below.

Start with the [local preview](#run-the-local-preview) to try the complete
proposal meeting. Use Indonesian for the interface and English for docs.
Preserve existing user edits. Build in a separate checkout or stop the dev
server first so that two Next.js processes never write to the same `.next`.

## Product and licensing decisions

- Live transcription and live retrieval with readable answers and citations
  are the primary workflow. A person in a meeting should be able to act on a
  verifiable answer while still listening. Never imply a generated answer
  when a fallback can only quote source material.
- Community stays MIT, useful on its own, including basic authentication, web,
  extension, recording, transcription, personal knowledge base, live Q&A, local
  notes, data controls, tests and operator-supplied models.
  The supplied [LaserFlow component](apps/web/src/components/LaserFlow.tsx)
  carries its own React Bits MIT + Commons Clause notice. Keep this notice
  with the component. It is included as part of Recaps only.
- Put new managed operations and commercial entitlements in a separate private
  recaps-cloud repository. Organization management, advanced roles, SSO, audit
  logs, organization retention and SLAs are future Enterprise work.
  [ADR 008](docs/adr/008-community-and-cloud.md) records the detailed boundary.
  Existing MIT code, including sandbox billing, stays here.
- Commercial follow-up after the screens: invitation pilot, measure Indonesian
  live accuracy and latency, validate cost per active customer, test a Plus
  price hypothesis of IDR 99,000 per month, and verify payment lifecycle,
  recovery and data deletion before charging anyone. No live price commitment.

## Completed in this milestone

- [x] Kept the centered hero, white beam, interactive proposal demo, compact
  team cards, scroll-driven storage illustration and folding free-plan ticket.
  The brand uses Mira from the existing cast. Primary actions stay monochrome.
  The hero's demo link uses a transparent fill and a thin contrasting border
  with the filled free-registration action beside it.
- [x] Reduced the title, supporting copy and section heading scale. The eight
  static icons include a face-to-face meeting. The FAQ explains browser tab
  audio and converting presentations and spreadsheets to PDF before upload.
  LaserFlow now measures the live demo surface, landing 13% of its width
  from the right edge (capped at 150 px). The white core spreads into pale
  blue, lilac, rose and peach along the frame. Fade the light under navigation,
  copy and controls. The demo keeps a 16:9 minimum footprint and expands
  to fit narrow screens. Reduced motion and a CSS fallback cover devices
  without animation or WebGL 2.
- [x] Simplified live setup to one form with a small Mira illustration. The
  recording consent checkbox remains required. The active transcript and
  Q&A retain the full workspace width. Live, upload, references and private
  sessions share a compact heading with task-specific pixel art. Use the same
  non-pixel WebP mascots as the landing page throughout the workspace and
  plan tickets. Keep Mira, Bima and Oka in that order in the upload area.
  Selecting a valid recording reveals the title, language and
  reference controls. Users can replace the recording or clear the selection
  before any upload begins.
- [x] Added public `/pricing` from the folding ticket and reused the plan
  comparison in `/app/usage`. The Plus amount is an illustrative monthly
  price. Only show sandbox checkout when the server advertises billing.
  The third ticket previews the Enterprise roadmap from ADR 008 in both
  views. All tickets share the pastel layout, with a pixel trail behind the
  mascots. Enterprise has no assigned price, checkout or active entitlements.
  There is no credit wallet or production payment flow in this revision.
- [x] Reworked sign-in and registration into one minimal layout. Mira and Bima
  appear with small audio meters that react to typing. Removed the pinned
  papers and oversized panel. Shared type, focus states, theme controls and
  reduced-motion behavior carry through to onboarding and public pages.
- [x] Connected account creation, sign-in, logout, onboarding, password changes,
  recovery and verification states. Email delivery requires an SMTP provider.
- [x] Added a loopback-only preview with real session cookies, three example
  meetings and one reference per sample account. Returning to the sample
  reopens the same data. A signed-in user can keep their own session or
  explicitly sign out to switch, resolving the reported `session_active` flow.
- [x] Connected responsive navigation, keyboard search, filters, consent,
  recording, uploads, live transcription and questions with source citations.
- [x] Added meeting rename, transcript corrections, persisted task completion,
  TXT and Markdown exports and confirmed deletion. The landing demo and the
  first example meeting use the same proposal, figures and source.
- [x] Connected the reference library, usage, account and retention settings,
  extension access and personal data controls. Private notes and audio reopen
  locally. After a first online visit the private editor works offline.
- [x] Added legal, status, offline and missing-page states. Fixed a mobile
  overflow and a server/client rendering mismatch in the page layout.
- [x] Aligned the RQ scheduler, WebSocket configuration and health routes.
  Configured Caddy to mask email links, OAuth parameters and WebSocket
  tickets in access logs. Added UI, sample session and Caddy checks to CI.
- [x] Updated the browser extension to resolve relative WebSocket URLs and
  display timestamps for live citations in the side panel.
- [x] Restyled the extension's side panel and settings with Mira and the
  Community color palette. The answer panel shows document excerpts and can
  focus an available transcript segment from its citation.
- [x] Required per-meeting recording confirmation in the panel and at the
  WebSocket ticket endpoint. Meeting detection continues to show reminders.
  Old automatic capture preferences no longer start recording.

## Screen map

| Area | Routes | What to try |
| --- | --- | --- |
| Public | `/`, `/privacy`, `/terms`, `/status` | Try the proposal, follow a citation, inspect service status |
| Account | `/login`, `/register`, `/onboarding` | Register or open an example, pick a recording mode |
| Workspace | `/app`, `/app/new`, `/app/live` | Search with Ctrl/Cmd + K, upload or start recording with consent |
| Meeting | `/app/m/[id]` | Open a meeting from the list, edit text, ask a question, check a task and reload |
| Library and controls | `/app/kb`, `/app/private`, `/app/usage`, `/app/settings` | Add a reference, reopen local notes, review usage or change retention |
| Fallbacks | `/offline.html` and any missing URL | Check recovery links and return to the app |

## Run the local preview

Use two terminals from the repository root. In the first, install the Python
environment and run the dedicated preview server on `127.0.0.1:8000`.

```powershell
cd apps/api
uv sync --frozen --extra dev
.\.venv\Scripts\python.exe local_preview.py
```

On Linux or macOS use `.venv/bin/python local_preview.py` for the last command.
In the second terminal start the web app on the origin allowed by the preview.

```powershell
cd apps/web
npm ci
npm run dev -- --hostname 127.0.0.1 --port 3210
```

Open [sign-in](http://127.0.0.1:3210/login). **Coba ruang contoh** creates
an isolated local sample without a shared password. **Lanjutkan ruang contoh**
resumes that sample. **Buka ruang saya** returns to a registered account.
**Keluar dan coba ruang contoh** signs out before starting a separate example.
Registration creates an actual local account. SQLite and files persist under
`apps/api/data/preview/`. Keep preview data, models, secrets and screenshots
of real accounts out of Git.

For real speech, install FFmpeg, use `uv sync --frozen --extra dev --extra ml`
and provide a compatible faster-whisper model including `model.bin` under
`apps/api/models/whisper-base/` before starting the API. Without that model
the preview uses a test transcript. Answers quote retrieved passages when
no generative provider is configured.

## Verification

Local results on 24 December 2026 for the implementation through `f8b4077`

| Check | Result | Coverage |
| --- | --- | --- |
| API | 47 passed | Authentication, isolation between accounts, data controls, quotas, ingestion, retrieval and live streaming |
| Web | Typecheck, lint and production build passed | Built in a separate directory to keep the running development server available |
| Browser UI | 21 passed | 17 routes or states at 320 and 1360 px in light mode and 390 px in dark mode, axe at 390 and 1360 px, keyboard search, reduced motion, private playback and offline reload |
| Local preview | 5 passed | Account creation and deletion, returning sessions, cited answers, persisted edits and tasks, exports, real upload and live speech through WebSocket |

GitHub Actions passed all seven checks on `2b5760b` before the extension
follow-up. The follow-up also passed the local API suite and extension build.
The extension job loads the packaged extension in Chromium and checks the
settings form, token persistence with a synthetic value, per-session consent,
small-width layouts and both themes. The Chromium job uses Ubuntu 24.04
for compatibility with the locked Playwright version.

The web production dependency audit found an outdated PostCSS copy bundled
through Next.js. The lockfile now resolves PostCSS to 8.5.35. The production
`npm audit` check reported zero advisories after the change.

The UI suite controls API responses for repeatable success and error states.
The preview suite runs against SQLite and the local API. The fifth preview
test uses a synthetic English WAV with a sentence about sending a proposal
on Friday. Set `RECAPS_SAMPLE_WAV` to its absolute path to include this test
with the local model. CI runs the other four preview tests without that file.

Follow [.github/workflows/ci.yml](.github/workflows/ci.yml) for the complete
commands. Run the API tests against an isolated test database. From `apps/web`
run `npm run typecheck`, `npm run lint`, `npm run build` and `npm run test:ui`
with `WEB_ORIGIN` pointing to the running production build and `CHECK_A11Y=1`.
Run `npm run test:preview` separately with both local servers running.
Set `BROWSER_CHANNEL=msedge` or `chrome` to use an installed browser.

## Remaining before a production pilot

- [ ] Review the latest PR checks and approve release separately. Validate
  the deployed proxy, streaming, workers, retention and recovery in staging.
- [ ] Exercise SMTP verification and reset links and Google OAuth with test
  providers. The local preview disables outbound mail and third-party sign-in.
- [ ] Measure Indonesian transcription quality and live latency with consented
  samples. Evaluate retrieval, citation correctness and cost with the chosen
  production models.
- [ ] Complete a payment sandbox lifecycle including cancellation and recovery,
  then choose whether to offer Plus. No live charges have been enabled.
- [ ] Verify capture of a real Meet, Zoom web and Teams web call and test a
  device microphone in the target browsers. Automated coverage includes the
  extension screens and the web live flow with simulated audio.
- [ ] Complete a security review in staging with the production integrations
  enabled. CodeQL and the automated permission and data-isolation tests cover
  the repository's configured CI checks.
