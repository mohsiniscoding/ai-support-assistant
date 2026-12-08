# Decisions

Each entry follows the
[architecture decision record](https://www.martinfowler.com/bliki/ArchitectureDecisionRecord.html)
pattern: the situation, the options, the evidence, the choice, and what it
costs. Numbers come from measurements made while building; the method and full
results are in [evaluation.md](evaluation.md).

| # | Decision | Area |
| --- | --- | --- |
| 1 | [Django and Django REST Framework](#1-django-and-django-rest-framework) | Backend |
| 2 | [Postgres with pgvector, not SQLite or a vector database](#2-postgres-with-pgvector-not-sqlite-or-a-vector-database) | Data |
| 3 | [Gemini for both embeddings and replies](#3-gemini-for-both-embeddings-and-replies) | AI |
| 4 | [Reply model: gemini-3.5-flash-lite](#4-reply-model-gemini-35-flash-lite) | AI |
| 5 | [Medium thinking](#5-medium-thinking) | AI |
| 6 | [Whole file up to 50,000 tokens, search above that](#6-whole-file-up-to-50000-tokens-search-above-that) | Retrieval |
| 7 | [Chunking: headings first, packed to 500 tokens](#7-chunking-headings-first-packed-to-500-tokens) | Retrieval |
| 8 | [Hybrid search with reciprocal rank fusion](#8-hybrid-search-with-reciprocal-rank-fusion) | Retrieval |
| 9 | [Exact search within one file, not the HNSW index](#9-exact-search-within-one-file-not-the-hnsw-index) | Retrieval |
| 10 | [Quote check, one retry, then "Unverified"](#10-quote-check-one-retry-then-unverified) | Reliability |
| 11 | [Reply rules: escalation, greetings, policy or example, placeholders](#11-reply-rules-escalation-greetings-policy-or-example-placeholders) | AI |
| 12 | [Companies and history private to each agent](#12-companies-and-history-private-to-each-agent) | Access |
| 13 | [Tokens in localStorage with a 7-day expiry](#13-tokens-in-localstorage-with-a-7-day-expiry) | Security |
| 14 | [Indexing during the upload, no task queue](#14-indexing-during-the-upload-no-task-queue) | Backend |
| 15 | [Frontend: Vite, React Router, TanStack Query, shadcn/ui](#15-frontend-vite-react-router-tanstack-query-shadcnui) | Frontend |

---

## 1. Django and Django REST Framework

**Context.** A JSON API with token login, file uploads, relational data and an
admin view, built in five days and easy to change by hand.

**Options.** Django + DRF; FastAPI + SQLAlchemy; Node (Express or Nest).

**Decision.** Django + DRF.

**Why.** The ORM, migrations, admin and token authentication come built in,
and it's the stack I know best, which matters for live changes. FastAPI would
need auth, migrations and admin assembled by hand.

**Trade-offs.** Requests are synchronous; the slow parts (AI calls, indexing)
hold a worker while they run (see [decision 14](#14-indexing-during-the-upload-no-task-queue)).

---

## 2. Postgres with pgvector, not SQLite or a vector database

**Context.** The app needs normal tables, vector similarity search and
full-text search, with several agents uploading at once.

**Options.**

| Option | Vectors | Full-text | Concurrent writes |
| --- | --- | --- | --- |
| SQLite + sqlite-vec + FTS5 | extension to load | FTS5, separate tables | one writer at a time |
| Postgres + pgvector | `vector` column, HNSW index | `tsvector`, GIN index | row locks (`select_for_update`) |
| Postgres + a vector database (Chroma, Pinecone) | yes | in Postgres | two systems to keep in step |

**Decision.** Postgres 17 with pgvector, in Docker Compose.

**Why.** One database holds the rows, the vectors and the full-text index, so
a guideline version and its chunks are saved in one transaction and searched
with one query. Uploads lock the company row so two uploads can't create the
same version number; SQLite needed a whole-database write lock for that. It
also matches how this would run in production.

**Trade-offs.** Reviewers need Docker. Compose starts it with one command and
fails clearly if a setting is missing.

---

## 3. Gemini for both embeddings and replies

**Context.** Retrieval needs an embeddings API; replies need a chat model. I
started with Anthropic for replies because I had credits.

**Options.** Anthropic for replies plus another provider for embeddings;
OpenAI for both; Gemini for both.

**Evidence (26 Nov, paid Tier 1 key).** `gemini-embedding-2` at 768
dimensions embedded 100 texts in 2.4 s and 300 in 6.3 s. The free tier allowed
only 100 texts a minute, too slow for a 10 MB file. Tier 1 allows 3,000
requests and 1M tokens a minute. Paid-tier content isn't used to train
Google's models.

**Decision.** Gemini for both, with one key. Anthropic was removed.

**Why.** Anthropic has no embeddings API, so it would have meant two providers,
two keys and two failure modes. One provider keeps setup to one key and one
billing cap.

**Trade-offs.** Gemini's busy models sometimes return 503 at peak times; a
fallback model handles that ([decision 4](#4-reply-model-gemini-35-flash-lite)).
Both providers sit behind small interfaces (`get_provider()`,
`get_embedder()`), so switching is contained.

---

## 4. Reply model: gemini-3.5-flash-lite

**Context.** Replies must be correct (right section, exact quotes, no invented
policy, no claimed actions) before they're cheap or fast.

**Options and evidence.** 16 cases, each run twice, through the real pipeline
with the corrective retry (27 Nov):

| Model | Fully correct | Errors | Median time | Per 1,000 replies |
| --- | --- | --- | --- | --- |
| **gemini-3.5-flash-lite** | **32/32** | 0 | 1.8 s | ~$1.10 |
| gemini-3.1-flash-lite | 31/32 | 0 | 1.8 s | ~$0.82 |
| gemini-4-carbon | 29/32 | 1 × 504, 2 cut off | 25.5 s | ~$22 |
| gemini-4-hydrogen | 25/32 | 6 × 503, 1 cut off | 6.4 s | ~$11 |

gemini-3.8-flash and gemini-4-argon were mostly rejected by Google (503/504).
Every Gemini 4 answer that did come back was correct; they lost on capacity and
thinking time, not accuracy.

**Decision.** `gemini-3.5-flash-lite`, with `gemini-3.1-flash-lite` as the
fallback when the main model returns 503 or 504 or times out.

**Why.** It was the only model with every case correct and no errors, at the
lowest latency. The fallback is nearly as accurate and on a different capacity
pool.

---

## 5. Medium thinking

**Context.** In manual testing, a follow-up ("It has been two weeks now") in a
chat about a torn book cover was answered as a late delivery. The earlier
message was being sent; the model ignored it. Prompt wording and putting the
history in the same turn didn't help.

**Evidence.** The full evaluation (23 cases × 3 runs, 28 Nov):

| Setting | Fully correct | Follow-up case | Median time | Output tokens per reply |
| --- | --- | --- | --- | --- |
| No thinking | 65/69 | 0/3 | 1.2 s | ~290 |
| **Medium thinking, 4,096-token limit** | **69/69** | **3/3** | 3.4 s | ~1,280 |

Low thinking didn't fix the follow-up; a larger model got it right but took
75 s. At a 2,048-token limit, thinking used up the budget and cut off two
replies.

**Decision.** `LLM_THINKING_LEVEL=MEDIUM`, `LLM_MAX_OUTPUT_TOKENS=4096`.

**Why.** Every check passes, including deciding whether a value is policy or an
example ([decision 11](#11-reply-rules-escalation-greetings-policy-or-example-placeholders)),
which also needs reasoning.

**Trade-offs.** Replies take about 2 s longer and use about 4× the output
tokens: about $3.70 instead of $1.10 per 1,000 replies at Google's standard
rates. Both are settings, so they can be turned down without code changes.

---

## 6. Whole file up to 50,000 tokens, search above that

**Context.** The requirements allow files up to 10 MB (about 2.6M tokens),
larger than a model's context window. The sample files are a few thousand tokens.

**Options.** Always search; always send the whole file; send whole files under
a threshold and search above it.

**Decision.** Send the whole file when its estimate is at most 50,000 tokens
(`FULL_FILE_MAX_TOKENS`); otherwise send the 12 best chunks
(`RETRIEVAL_TOP_K`).

**Why.** With the whole file, the AI sees every rule and retrieval can't miss
the right section. Above the threshold, each reply would get slower and pricier
for little gain, and past the context window it's impossible anyway. 12 chunks
of about 500 tokens is roughly 6,000 tokens of guidelines per reply.

**Trade-offs.** Two code paths to test; `RETRIEVAL_MODE=always` forces search
on small files for testing.

---

## 7. Chunking: headings first, packed to 500 tokens

**Context.** Uploaded files have no fixed format. Each chunk is one embedding
request, and Tier 1 allows 3,000 a minute.

**Decision.**

```mermaid
flowchart TD
    A["Normalise line endings,<br/>tabs, control characters"] --> B{"Headings found?<br/>numbered, Markdown,<br/>underlined, ALL CAPS"}
    B -- yes --> C["One unit per section"]
    B -- no --> D["Split recursively:<br/>paragraphs, lines,<br/>sentences, words"]
    C --> E{"Section over 600 tokens?"}
    E -- yes --> F["Split it into parts<br/>with 60 tokens of overlap"]
    E -- no --> G["Pack neighbouring whole sections<br/>up to ~500 tokens,<br/>never cutting a section"]
    D --> G
    F --> H["Chunks keep their headings"]
    G --> H
```

**Evidence.**

| Measurement | Result |
| --- | --- |
| 10 MB of sample-sized sections, one section per chunk | 17,921 chunks, ~6.6 min to embed on Tier 1 |
| Same file, packed | 6,007 chunks, uploaded in 3 min 22 s (paced by the token limit), peak memory 416 MB |
| Retrieval benchmark, packed against unpacked | Same top-12 result (24/24); unpacked ranked the right chunk 1st slightly more often (vector 23 against 21 of 24) but took 426 s against 206 s to index |

Tokens are estimated as characters ÷ 4, deliberately cautious: Gemini counted
about 5 characters per token on the samples.

**Why.** Headings keep each rule with its title. Packing cuts embedding
requests by two thirds with no measured loss in what the AI receives.

**Trade-offs.** A packed chunk mixes up to a few small sections, which dilutes
its vector a little; fusion with keyword search covers that.

---

## 8. Hybrid search with reciprocal rank fusion

**Context.** Customers paraphrase ("my parcel never turned up"), and they also
use exact terms the guidelines use (MTU, ipleak.net, backorder).

**Options.** Keyword search only; vector search only; both, fused.

**Evidence.** The 17 real sample sections were hidden in a generated 10 MB file
(about 6,000 chunks), and 24 customer messages had to find them
([method](evaluation.md#retrieval)). The top 12 is what the AI receives.

| Test | Keyword | Vector | Hybrid |
| --- | --- | --- | --- |
| Fair test: unrelated filler, in the top 12 | 21/24 | 24/24 | **24/24** |
| Fair test, ranked 1st | 16/24 | 21/24 | 21/24 |
| Hard test: look-alike filler on the same topics, in the top 12 | 13/24 | 8/24 | **13/24** |

```mermaid
flowchart LR
    P["'My parcel never turned up'<br/>no shared words"] --> V["Vector search finds<br/>Shipping Issues"]
    E["'Should I change the MTU?'<br/>rare exact term"] --> K["Keyword search finds<br/>Frequent Disconnections"]
    V --> F["Fusion keeps both"]
    K --> F
```

**Decision.** Run both searches (50 candidates each) and combine them with
reciprocal rank fusion, `score = Σ 1 / (60 + rank)`.

**Why.** Hybrid was never worse than the better single method in the top 12.
When many sections cover the same topic, the words only the right section uses
are what find it, and vector search alone dropped to 8 of 24. Keyword search is
also the fallback when the embedding API is down.

**Trade-offs.** Fusion favours chunks both lists agree on, so a strong match in
one list can rank lower (one case dropped from 2nd to 9th). It is still in the
top 12.

---

## 9. Exact search within one file, not the HNSW index

**Context.** Chunks have an HNSW index for fast approximate search. Every search
is limited to one guideline version.

**Evidence (27 Nov).** For one version, Postgres chose the guideline index and
an exact sort, so results are complete. With HNSW forced, a filtered search
found only 33 of 40 chunks (34 with pgvector's iterative scans): HNSW finds the
nearest vectors across all companies first, then filters.

**Evidence (30 Nov).** Postgres doesn't always choose the exact plan. With
fresh table statistics in the test database it sometimes picked HNSW and found
none of a small file's chunks, so a retrieval test failed about one run in four.

**Decision.** Force exact search within the file: order by `distance + 0`,
which the HNSW index can't serve, so Postgres always reads that file's chunks
and sorts them. The HNSW index stays for searches across all companies.

**Why.** A single file has at most about 6,000 chunks; an exact search takes
about 12 ms. Completeness matters more than the milliseconds HNSW would save,
and leaving the choice to the planner made results depend on its statistics.

---

## 10. Quote check, one retry, then "Unverified"

**Context.** The AI could paraphrase a guideline and present it as a quote, or
write "I have refunded you" when the agent hasn't.

**Options.** Trust the model; fail the reply when a check fails; check, retry
once with the problems listed, and label what still fails.

**Evidence.** The corrective retry, with a prompt rule to rewrite past-tense
sample replies, took Flash Lite from 81–90% to 96–100% in the model evaluation.
Manual testing found a reply citing only "Approach to solve:", a real but
meaningless label, which led to rejecting headings and labels as quotes.

**Decision.** Every quote must appear word for word in the text the AI was sent
and be guidance rather than a heading or label; the reply must not claim
finished actions. One corrective retry, then the reply is saved with an
**Unverified** badge.

**Why.** The agent still gets a useful draft, but can see when it isn't
backed by the guidelines. Failing it outright would leave them with nothing.

---

## 11. Reply rules: escalation, greetings, policy or example, placeholders

**Context.** Testing with real messages showed four behaviours to settle.

| Situation | Rule | Source |
| --- | --- | --- |
| The guidelines don't cover a clear question | Escalate; the steps name the uncovered topic | Requirements and prompt |
| A message with no request, such as "Hi" | Ask how to help; don't escalate | Testing |
| A value such as a discount | A rule in a section's steps is policy and goes in the reply; a value only in a sample reply is an example, so the reply gets a placeholder and the steps tell the agent | Requirements: the AI decides when a value such as a discount is company policy and when it is not |
| The customer didn't give their name | Write `[Name]` for the agent to fill in | Requirements: placeholders are fine |

```mermaid
flowchart TD
    V["A value such as '10% discount'"] --> Q{"Stated as a rule<br/>in a section's steps?"}
    Q -- yes --> R["Use it in the reply"]
    Q -- "only in a sample reply" --> P["Reply: [discount] placeholder<br/>Steps: 'the sample offers 10%;<br/>not set as policy'"]
    Q -- "marked 'for example'" --> N["Never copy it"]
```

**Evidence.** Evaluation cases cover each rule: the bookstore's "10%" must reach
the steps but not the reply; a test-only file stating "15% when more than
7 days late" must put 15% in the reply; an unsigned message must get `[Name]`.
All pass with the chosen settings.

**Trade-offs.** The app highlights every `[…]` placeholder so the agent fills
it in before sending.

---

## 12. Companies and history private to each agent

**Context.** Who sees which companies and chats had to be decided.

**Evidence.** The requirements say users should only see their own chat
history. For companies there were two models: an admin who allocates
companies, or each agent accessing only the companies they created. The
second was chosen.

**Decision.** Each agent owns the companies they create and sees only their own
chats. Every lookup goes through `companies_for(user)` or
`conversations_for(user)`; anything else gives 404.

**Why.** It matches agents uploading their own guidelines files and gives
sign-up a purpose. Company names are unique per agent, so two agents can each
have a company with the same name.

**Trade-offs.** No sharing between agents. An admin role is the natural next
step.

---

## 13. Tokens in localStorage with a 7-day expiry

**Context.** Tokens saved in the database are acceptable for this project.

**Options.** Token in `localStorage`; in memory only; Django session in an
httpOnly cookie.

**Decision.** DRF tokens in `localStorage`. They expire 7 days after login
(`TOKEN_TTL_DAYS`), are deleted on logout, and an expired token is replaced at
the next login.

**Why.** Simple, and it survives refreshes and tabs. The XSS risk is kept low:
React escapes all output, AI replies and customer messages are shown as plain
text, and no third-party scripts are loaded.

**Trade-offs.** A script injected into the page could read the token.
httpOnly cookies would close that, at the cost of CSRF handling on every
request (about 1.5 hours of work); that's the production upgrade. DRF tokens
never expire on their own, hence the 7-day rule.

---

## 14. Indexing during the upload, no task queue

**Context.** Embedding a 10 MB file takes about 3½ minutes.

**Options.** Index during the upload request; a task queue (Celery with Redis,
or `django-tasks`) with progress polling.

**Decision.** Index during the upload. The app shows the upload progress, then
"Indexing guidelines… large files can take a few minutes".

**Why.** No extra services for reviewers to run. The sample files index in a
second or two. Indexing lives in one function (`index_text`), so moving it to
a background job later is a small change.

**Trade-offs.** A large upload holds a worker and the browser request for
minutes. The embedding rate limiter counts within one process, so two large
uploads in separate processes can exceed Gemini's limit.

---

## 15. Frontend: Vite, React Router, TanStack Query, shadcn/ui

**Context.** An internal tool behind a login that should look polished and stay
easy to change by hand.

| Need | Choice | Not chosen, and why |
| --- | --- | --- |
| Build | Vite + React + TypeScript | Next.js: server rendering and SEO don't help a tool behind a login, and server components add rules to get wrong live |
| UI | shadcn/ui with preset `bciwdj3g` on Radix, its blocks and Sidebar; AI Elements for the chat; a Base UI combobox for searchable filters | Hand-built components; component libraries with their own APIs |
| Routing | React Router, one `routes.tsx` list | TanStack Router: typed routes are more than five pages need |
| Server data | TanStack Query | A hand-written hook: no caching, refresh after uploads, or smooth paging |
| Tests | Vitest + Testing Library + MSW | Playwright: needs the whole stack and a browser download to run |

**Why.** Each choice is the widely known default, so a new reader can follow
the code. State lives in the URL, so refreshes, Back and links keep the chat,
filter and page.
