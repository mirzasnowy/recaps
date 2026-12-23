# Recaps implementation plan

## Resume here

The active priority is the full product UI. Keep the approved landing hero,
its white beam, the working demo, the team cards and the folding free plan.
Use Indonesian for the UI and English for documentation. Keep user edits in
the working tree. Never run a production build into the dev server's active
.next directory.

## Product and licensing decisions

- Live transcription and live retrieval with readable answers and citations
  are the primary workflow. A person in a meeting should be able to act on a
  verifiable answer while still listening. Never imply a generated answer
  when a fallback can only quote source material.
- Community stays MIT, useful on its own, including basic authentication, web,
  extension, recording, transcription, personal knowledge base, live Q&A, local
  notes, data controls, tests and operator-supplied models.
- Put new managed operations and commercial entitlements in a separate private
  recaps-cloud repository. Organization management, advanced roles, SSO, audit
  logs, organization retention and SLAs are future Enterprise work.
  [ADR 008](docs/adr/008-community-and-cloud.md) records the detailed boundary.
  Existing MIT code, including sandbox billing, stays here.
- Commercial follow-up after the screens: invitation pilot, measure Indonesian
  live accuracy and latency, validate cost per active customer, test a Plus
  price hypothesis of IDR 99,000 per month, and verify payment lifecycle,
  recovery and data deletion before charging anyone. No live price commitment.

## Screen work

- [ ] Provide a localhost preview with real sessions and isolated sample meetings.
- [ ] Login, registration, verification, recovery, onboarding and error states.
- [ ] Responsive application frame, meetings, search and filters.
- [ ] Recording and consent, upload, live transcript and sourced questions.
- [ ] Meeting detail, editing, tasks that survive reload, exports and deletion.
- [ ] Reference library, private notes, usage and settings.
- [ ] Legal pages, service status, offline and not-found states.
- [ ] Verify keyboard use, small phones, desktop, both themes and reduced motion.
- [ ] Record passing checks and explicit production gaps below.

## Verification

Follow the checks in .github/workflows/ci.yml. Run the API tests on the isolated
test database. In apps/web run npm run typecheck, npm run lint, npm run build
and npm run test:ui against a separate production build with WEB_ORIGIN set.
Use CHECK_A11Y=1 for the browser accessibility scan. Test actual cookie login,
an isolated preview user and real API calls separately from mocked UI flows.
Do not commit local data, screenshots of real accounts, downloaded models or secrets.
