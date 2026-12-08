# Development

Task-focused guides. For setup, start with the
[Quick start](../README.md#quick-start).

- [Running without a Gemini key](#running-without-a-gemini-key)
- [Demo data](#demo-data)
- [Uploading a 10 MB file](#uploading-a-10-mb-file)
- [Tests and checks](#tests-and-checks)
- [Configuration](#configuration)
- [Logging](#logging)
- [Admin site](#admin-site)
- [Other commands](#other-commands)
- [Troubleshooting](#troubleshooting)

## Running without a Gemini key

Set these in `.env`, then restart `make run`:

```bash
LLM_PROVIDER=fake
EMBEDDINGS_PROVIDER=fake
```

| What | Without a key |
| --- | --- |
| Demo data (`make seed`) | Works fully: the stored chats are real recorded replies |
| New chat replies | A fixed demo reply quoting the first guideline line, labelled "Demo reply, no AI" |
| Uploads | Work; chunks get word-hash vectors instead of real embeddings |
| Search on large files | Runs, but vector results are not meaningful; keyword search still works |

The test suite always uses the fake providers, whatever `.env` says.

## Demo data

```bash
make seed
```

Creates `emma` (Inkwell Books, Cascade VPN) and `james` (Cascade VPN), password
`password!1`, with six chats. It makes **no AI calls**: the guideline chunks,
their embeddings and the chats are stored in
`backend/assistant/seed/demo_data.json`.

- Running it again replaces only those two agents and their data; other
  accounts are untouched.

To try paging and scale, add a third agent, `demo` (same password), with 20
companies, 40 chats each and 50 replies per chat (800 chats, 40,000 replies).
It reuses the recorded replies, so it makes no AI calls either, and takes
about 4 seconds, so it's kept out of the plain seed:

```bash
make seed-demo-account
```

- Both seed commands refuse to run unless `DJANGO_DEBUG=true`.
- If the embedding model in `.env` differs from the one the stored vectors were
  made with, it stops and asks you to re-record.

To re-record after changing the prompt, the reply model or the embedding model
(a few cents, needs a key):

```bash
cd backend && uv run python manage.py seed_demo --record
```

This re-embeds the sample files and sends each demo message through the real
pipeline, then saves the results and seeds as usual.

## Uploading a 10 MB file

```bash
make large-file   # writes example_guidelines/generated/large_guidelines.txt
```

Upload it from **Companies → Add company**. With Gemini it makes about 6,000
chunks and takes about 3½ minutes (about $0.55); the dialog shows the upload,
then "Indexing guidelines…". Replies for that company then say "12 of 6,0xx
chunks" instead of "Full guidelines".

The generated file is filler built from random combinations of steps, so
replies from it read oddly (for example asking a customer with a missing order
for an error code). It's for checking scale and speed; judge reply quality on
the sample files.

## Tests and checks

| Command | What runs |
| --- | --- |
| `make test` | Django tests (fake AI providers, Postgres) then Vitest tests (the API faked with MSW) |
| `make lint` | Ruff, then ESLint, TypeScript (`tsc`) and Prettier |
| `make format` | Ruff fixes and formatting, then Prettier |

Run one backend test module, or the frontend tests in watch mode:

```bash
cd backend && uv run python manage.py test assistant.tests.test_api
cd frontend && npx vitest
```

## Configuration

Every setting is an environment variable in `.env`; `.env.example` lists them
with defaults.

| Setting | Default | What it controls |
| --- | --- | --- |
| `DJANGO_SECRET_KEY` | | Required; any long random string |
| `DJANGO_DEBUG` | `false` | `true` for local development (and needed by the seed) |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1` | Comma-separated host names the app may be served under |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING` or `ERROR`; see [Logging](#logging) |
| `GEMINI_API_KEY` | | Embeddings and replies |
| `LLM_PROVIDER`, `EMBEDDINGS_PROVIDER` | `gemini` | `fake` runs without a key |
| `LLM_MODEL`, `LLM_FALLBACK_MODEL` | `gemini-3.5-flash-lite`, `gemini-3.1-flash-lite` | Reply model, and the one asked on 503, 504 or timeout |
| `LLM_THINKING_LEVEL` | `MEDIUM` | Empty, `MINIMAL`, `LOW`, `MEDIUM` or `HIGH` |
| `LLM_MAX_OUTPUT_TOKENS` | `4096` | Includes thinking tokens |
| `LLM_TIMEOUT_SECONDS` | `45` | Per AI request |
| `FULL_FILE_MAX_TOKENS` | `50000` | Files up to this size go to the AI whole |
| `RETRIEVAL_MODE` | `auto` | `always` searches even small files |
| `RETRIEVAL_TOP_K`, `RETRIEVAL_CANDIDATES` | `12`, `50` | Chunks sent to the AI; candidates per search method |
| `CHUNK_TARGET_TOKENS`, `CHUNK_MAX_TOKENS`, `CHUNK_OVERLAP_TOKENS` | `500`, `600`, `60` | Changing them means re-uploading guidelines |
| `MAX_HISTORY_EXCHANGES`, `HISTORY_MAX_TOKENS` | `50`, `20000` | Earlier replies sent with a follow-up |
| `MAX_GUIDELINE_BYTES` | `10485760` | Largest upload (10 MB) |
| `TOKEN_TTL_DAYS` | `7` | Days a login lasts |
| `CHAT_RATE_LIMIT` | `30/min` | Chat messages per agent |
| `EMBEDDING_MODEL`, `EMBEDDING_DIMENSIONS` | `gemini-embedding-2`, `768` | Changing them means re-embedding every guideline |
| `EMBEDDING_REQUESTS_PER_MINUTE`, `EMBEDDING_TOKENS_PER_MINUTE` | `2700`, `900000` | Kept under Gemini Tier 1 (3,000 and 1M a minute) |
| `EMBEDDING_BATCH_SIZE`, `EMBEDDING_CONCURRENCY` | `100`, `4` | Texts per embedding request, and requests in flight at once |
| `POSTGRES_*` | | Database; Compose reads the same values |

## Logging

Logs go to stdout. At `LOG_LEVEL=INFO` (the default) the app writes one line
per AI reply and per indexed upload, and a warning for every AI failure:

```
2026-12-08 11:46:48 INFO assistant.services: Exchange 240144: gemini-3.5-flash-lite, verified=True, tokens in=2883 cached=0 out=1757, 4486ms
2026-12-08 11:46:40 INFO retrieval.indexing: Indexed 5 chunks (1969 tokens) in 0.8s
```

Customer messages and replies are never logged. Tests run with `WARNING` so
their output stays quiet; set `LOG_LEVEL` to see more.

## Admin site

Django's admin, at http://127.0.0.1:8000/admin/, shows companies, guideline
versions, chunks and chats. Create a login for it with:

```bash
cd backend && uv run python manage.py createsuperuser
```

Upload new guidelines through the app, not by editing them in the admin: the
AI reads the chunks made at upload time.

## Other commands

| Command | What it does |
| --- | --- |
| `make down` | Stop Postgres, keeping its data |
| `make check-embeddings` | Embed a few sentences with Gemini to check the key works |
| `make shell` | Open a Django shell |

## Troubleshooting

| Problem | Fix |
| --- | --- |
| `make up` fails with "no space left on device" | Docker's disk is full. In Docker Desktop, raise the disk limit, or run `docker builder prune` to remove build cache. |
| Compose says a `POSTGRES_` variable is missing | Copy `.env.example` to `.env` and fill it in. |
| Port 5433 or 5173 is already in use | Another Postgres or Vite is running. Stop it, or change `POSTGRES_PORT` in `.env`. |
| "Your session ended. Log in again." after `make reset` or `make seed` | The account's token was deleted with the data. Log in again. |
| Gemini returns 429 during an upload | The embedding rate limit was reached, usually by two large uploads at once. Wait a minute and try again. |
| A reply fails with 503 | Gemini was busy and the fallback model was busy too. Click Retry. |
| `seed_demo` says the stored embeddings don't match | You changed `EMBEDDING_MODEL` or `EMBEDDING_DIMENSIONS`. Run `seed_demo --record` with a key. |
| `make test` can't create the test database | Start Postgres with `make up`. |
