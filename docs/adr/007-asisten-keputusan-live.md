# ADR 007 — Decision Support During Meetings

## Decision

The main Recaps workflow lets users read the transcript, ask questions, and
receive sourced answers before the meeting ends. The web app and Chrome
extension share the meeting API. Uploads, summaries, and post-meeting Q&A
remain available. Visual design and shortcuts are separate decisions.

## How it works

- Include recent finalized utterances while recording continues. Search earlier
  portions of the same meeting, scoped to the same account.
- Search documents owned by the user when both the meeting and question allow
  it. Add context from up to three recent utterances to retrieval so a short
  question like “What should I say?” can find relevant documents.
- Use `[L…]` for recent speech, `[T…]` for older transcript excerpts, and
  `[K…]` for documents. Users can check the timestamp or the document name and
  page when available. Citation validation verifies that the reference was in
  the supplied context. Quality evaluation checks whether it supports the claim.
- When users ask for advice, instruct the model to lead with an action or a
  line they can say, then explain the reason and material conditions or risks.
  If the evidence is insufficient, ask for clarification. Answer factual
  questions directly. The extractive fallback displays excerpts when a
  generative model is unavailable.

## Consequences

Semantic search over earlier content embeds up to 16 candidates per question.
In long meetings, keyword overlap helps select candidates from up to 2,000
segments preceding the latest window. Older sections and paraphrases screened
out during candidate selection can be missed. This bounds work per question
without making every recorded utterance run through an extra model.

## Verification criteria

An integration test sends PCM over WebSocket and requests advice before the
session ends. Check that context includes the expected utterances and
documents, unknown references are removed, documents from other accounts
stay excluded, knowledge base settings are respected, and earlier passages can
be retrieved. Before testing paid adoption, measure quality and response time
with production ASR and LLM models on Indonesian and mixed-language meetings.
See [Engineering notes](../engineering-notes.md) for available results.
