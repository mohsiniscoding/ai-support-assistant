# AI Support Assistant

[![CI](https://github.com/mohsiniscoding/ai-support-assistant/actions/workflows/ci.yml/badge.svg)](https://github.com/mohsiniscoding/ai-support-assistant/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

A production-grade **retrieval-augmented generation (RAG)** application for
customer-support teams. An agent picks a company, pastes a customer's message,
and gets a suggested reply grounded in that company's support guidelines, with
the steps to take and the exact guideline passages it is based on, each one
verified against the source.

Built with Django REST Framework, Postgres + pgvector, Google Gemini and a
React 19 + TypeScript frontend. Measured with its own evaluation suites,
tested end to end without an API key, and documented decision by decision.

![An agent pastes a customer's message and gets a verified reply with steps and sources](docs/images/send-message.gif)

| A verified reply with its sources, then a follow-up that escalates | History: 800 chats, searchable by company and paged |
| --- | --- |
| ![Chat page showing a verified reply, its guideline quotes and an escalated follow-up](docs/images/chat.png) | ![History page listing 800 chats with a company filter and numbered pages](docs/images/history.png) |

- [Highlights](#highlights)
- [How a reply is made](#how-a-reply-is-made)
- [Quick start](#quick-start)
- [Demo logins](#demo-logins)
- [Documentation](#documentation)
- [Project layout](#project-layout)
- [Commands](#commands)
- [Production readiness](#production-readiness)
- [Roadmap](#roadmap)
- [License](#license)

## Highlights

**Retrieval**
- **Heading-aware chunking.** Guidelines are split on their own section
  headings and packed to about 500 tokens, so a chunk never cuts a section in
  half.
- **Hybrid search.** Postgres full-text search (exact terms such as error codes
  and product names) and pgvector similarity (paraphrases) are fused with
  reciprocal rank fusion, then the top 12 chunks go to the model.
- **Exact search within a file.** Vector search over one guideline version is
  always exact, never the shared approximate index, so results are complete.
- **Whole file when it fits.** Files up to 50,000 tokens are sent whole;
  search only starts for large files (tested with 10 MB, about 6,000 chunks).
  Follow-ups are searched with the previous message for context.

**Grounding and safety**
- **Structured output:** reply, steps for the agent, citations and an
  escalation flag.
- **Quote verification.** Every quoted passage is checked word for word
  against the exact text the model saw, and replies that claim actions the
  agent hasn't taken are flagged. Failures get one corrective retry, then the
  reply is saved as **Unverified** instead of being shown as trusted.
- **Knows when to stop.** Questions the guidelines don't cover are escalated;
  a value that only appears in a sample reply (such as a "10% discount") is
  left as a placeholder for the agent to confirm; customer text is treated as
  data, and prompt-injection attempts are part of the evaluation.

**Evaluation**
- **Replies:** 23 cases × 3 runs score escalation, follow-ups, another
  language, names, greetings, prompt injection and the policy-or-example rule.
  Current result: **68/69** fully correct, every quote exact.
- **Model and settings chosen by measurement:** four models and three thinking
  settings compared on accuracy, latency and cost.
- **Retrieval benchmark:** keyword vs vector vs hybrid search on a generated
  10 MB file, scored by rank and MRR.

**Reliability and cost**
- Every reply is saved, failed ones included, so the agent can retry; a
  fallback model takes over on 503, 504 or timeout; chat and login are rate
  limited.
- Guidelines are versioned: a new upload never changes the answers in earlier
  chats.
- About **3.5–4 s median** per reply and about **$3.70 per 1,000 replies**; token
  usage is stored with every reply.

**Engineering**
- 190 backend and 25 frontend tests, all running against fake AI providers, so
  CI needs no secrets. GitHub Actions runs lint, tests and the build.
- Ruff, ESLint, TypeScript and Prettier; a typed API client; configuration
  from environment variables; structured logs for every reply and upload.
- Fifteen recorded decisions, each with options, evidence and reasons.

**Product**
- Per-agent privacy: agents see only their own companies and chats.
- A chat page with a company switcher, a searchable History with numbered
  pages, and the exact chunks search used shown under each reply.
- Light and dark themes, and layouts that work on phones.

## How a reply is made

```mermaid
flowchart LR
    M["Customer message"] --> S{"File over<br/>50,000 tokens?"}
    S -- no --> W["Send the whole file"]
    S -- yes --> H["Hybrid search:<br/>keyword + vector, fused (RRF)"]
    H --> T["Top 12 chunks"]
    W --> G["Gemini: structured reply,<br/>steps, citations, escalation"]
    T --> G
    G --> V{"Every quote found<br/>word for word?"}
    V -- yes --> OK["Saved as Verified"]
    V -- no --> R["One corrective retry"] --> V2{"Fixed?"}
    V2 -- yes --> OK
    V2 -- no --> U["Saved as Unverified"]
```

More diagrams, for upload and indexing, search and the data model, are in
[docs/architecture.md](docs/architecture.md).

## Quick start

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/),
[uv](https://docs.astral.sh/uv/) and Node.js 22 or newer.

```bash
cp .env.example .env   # set DJANGO_SECRET_KEY, POSTGRES_PASSWORD and GEMINI_API_KEY
make up                # start Postgres with pgvector
make install           # backend and frontend dependencies
make migrate           # create the tables
make seed              # demo agents, companies and chats (no AI calls)
```

Then run the API and the app in two terminals:

```bash
make run    # API on http://127.0.0.1:8000
```

```bash
make web    # app on http://localhost:5173
```

**No Gemini key?** Set `LLM_PROVIDER=fake` and `EMBEDDINGS_PROVIDER=fake` in
`.env`. Everything runs, the seeded chats still show real recorded replies, and
new replies are marked "Demo reply, no AI". See
[docs/development.md](docs/development.md#running-without-a-gemini-key).

## Demo logins

`make seed` creates two agents, and `make seed-demo-account` adds a third. All
use the password `password!1`.

| Agent | Username | Companies |
| --- | --- | --- |
| Emma Clarke | `emma` | Inkwell Books, Cascade VPN |
| James Turner | `james` | Cascade VPN |
| Demo Agent | `demo` | 20 companies with 800 chats, for paging and scale |

Logging in as each one shows that companies and chats are private. You can
also create your own account from the **Sign up** link.

## Documentation

| Read this | To learn |
| --- | --- |
| [Architecture](docs/architecture.md) | How the pieces fit, with flowcharts of upload, search and reply, and the data model |
| [Decisions](docs/decisions.md) | Every major choice (model, search, chunking, database and more), the options, the evidence and why |
| [Evaluation](docs/evaluation.md) | How replies and retrieval were measured, the full results, and how to rerun them |
| [API](docs/api.md) | Every endpoint with request and response examples |
| [Development](docs/development.md) | Running without a key, configuration, logging, demo data, a 10 MB upload, and troubleshooting |

## Project layout

```
backend/                 Django 5.2 + Django REST Framework
  config/                settings, URLs, logging, test runner (forces fake AI providers)
  accounts/              sign-up, login, logout, 7-day tokens
  companies/             companies and guideline versions, per-agent access
  retrieval/             chunking, Gemini embeddings, hybrid search, benchmark
  assistant/             chats, AI replies, quote check, evaluation, demo seed
frontend/src/            React 19 + Vite + TypeScript
  routes.tsx             every page in one list; the navbar reads it
  api/                   one function per endpoint; client.ts adds the token
  auth/                  login and sign-up pages, session handling
  features/              chat, history, companies: one folder per page
  components/            shadcn/ui, AI Elements and shared list pieces
docs/                    the documentation above
example_guidelines/      two sample guidelines files (an online bookstore and a VPN service)
.github/workflows/       CI: lint, tests and build on every push
docker-compose.yml       Postgres 17 with pgvector
```

## Commands

| Command | What it does |
| --- | --- |
| `make test` | Backend and frontend tests. They use fake AI providers and never call paid APIs. |
| `make lint` | Ruff for the backend; ESLint, TypeScript and Prettier for the frontend |
| `make format` | Fix lint issues and format everything |
| `make seed` | Recreate the demo agents and their data (no AI calls) |
| `make seed-demo-account` | Also create `demo`, with 20 companies and 40,000 replies, for paging and scale (about 4 seconds, no AI calls) |
| `make eval-replies` | Score AI replies on 23 cases, 3 runs each (about 25 cents) |
| `make eval-retrieval` | Compare keyword, vector and hybrid search on a 10 MB file (about $0.55 the first time, then free) |
| `make large-file` | Write a realistic 10 MB guidelines file for upload tests |
| `make reset` | Delete the database and start empty (asks first) |
| `make help` | List every command |

## Production readiness

**In place**
- Grounded, verified replies with an honest Unverified state, and evaluation
  suites to catch regressions before a prompt or model change ships.
- Every request scoped to the signed-in agent; tokens that expire after 7 days;
  rate limits on login, sign-up and chat; upload size and type checks.
- Failures saved and retryable, a fallback model, timeouts on every AI call,
  and versioned guidelines.
- Configuration through environment variables (`DJANGO_ALLOWED_HOSTS`,
  `LOG_LEVEL`, models, limits and more; see `.env.example`), logs to stdout,
  and CI on every push.

**Before a real deployment**
- Serve Django with gunicorn behind HTTPS, build the frontend as static files,
  and package both in a container.
- Move indexing of large uploads to a background job (a 10 MB file takes about
  3½ minutes during the request today).
- Send logs and errors to a service such as Sentry or an OpenTelemetry
  collector.

## Roadmap

**Retrieval quality**
- A reranking step after hybrid search, measured with the retrieval benchmark.
- Query rewriting for follow-ups, instead of joining the previous message.
- Evaluation sets per company, built from real, anonymised conversations.

**Answers**
- Stream replies token by token (server-sent events), so the first words appear
  in under a second.
- Ask the customer a clarifying question when a request is too vague to match a
  section, instead of escalating.
- Treat uploaded guideline text strictly as data, with tests for instructions
  hidden inside guideline files.
- A tone setting (friendly, formal, concise) and agent feedback (helpful or
  not) on each reply, feeding the evaluation set.

**Platform**
- Background indexing with progress reporting for large uploads.
- An admin role that assigns companies to agents, built on Django model
  permissions and one shared queryset method for access.
- Cursor pagination for long chats ("Load earlier messages").
- httpOnly-cookie sessions instead of `localStorage` tokens, and a generated
  OpenAPI schema.

**Operations**
- A Dockerfile and deployment guide, with health checks.
- Tracing for each reply (retrieval, model call, verification), and a cost
  dashboard built from the token counts already stored per reply.
- Run the reply evaluation on a schedule, with a spending cap, and alert on
  regressions.
- Split the frontend bundle by page (it is about 850 kB, 270 kB compressed).

## License

[MIT](LICENSE)
