# ADR 008 — Community, Cloud and Enterprise

## Decision

This repository is Recaps Community. Original code and documentation here use
the [MIT license](../../LICENSE). Preserve the license notice in copies. Model
weights, dependencies and third-party assets retain their own terms.

| Edition | What belongs there | Where it lives |
| --- | --- | --- |
| Community | Web and PWA, browser extension, login and personal accounts, database, audio processing and model adapters, live transcription, retrieval, Q&A with citations, summaries, tasks, Private mode, export and deletion, user-supplied provider configuration, Docker Compose, tests and evaluations | This repository, MIT |
| Managed Cloud | Production payments and subscription entitlements, fleet scheduling, cost-based provider routing, abuse controls at service scale, operator tools, customer support and managed disaster recovery | Proposed private repository `recaps-cloud`, deployed separately |
| Enterprise | Organization workspaces and permissions, SSO/SAML, audit logs, company retention policies, custom integrations, dedicated deployments and support guarantees | Future commercial services outside this repository |

A self-hosted installation must work independently of any Recaps subscription
service. The operator pays for compute, storage, models and provider calls.
Cloud customers pay for managed capacity, maintenance and support. Hosted
quotas limit service usage. They convey no exclusive rights over MIT code.

## Implementation boundary

- Existing plan tables, quotas, interfaces and sandbox checkout code in this
  tree remain MIT. Keep a usable local path when providers are absent.
- Put new production payment processing, tenant administration and operator
  credentials in the private service. Keep client-facing contracts and
  self-hostable defaults here. Enforce hosted limits on the server.
- Never commit customer data, model caches, tokens or production secrets.
  A feature flag controls availability. It cannot hide distributed source.
- This decision records the intended split. It does not provision a private
  repository, deploy a paid service or change previously granted permissions.
