# Architecture

How the parts fit together. For why each part was chosen, see
[decisions.md](decisions.md).

- [System overview](#system-overview)
- [Uploading guidelines](#uploading-guidelines)
- [Answering a message](#answering-a-message)
- [Choosing what the AI reads](#choosing-what-the-ai-reads)
- [Hybrid search](#hybrid-search)
- [Checking the reply](#checking-the-reply)
- [Login and access](#login-and-access)
- [Data model](#data-model)
- [Frontend](#frontend)

## System overview

```mermaid
flowchart LR
    agent([Support agent]) --> web["React app<br/>Vite, shadcn/ui"]
    web -- "/api, token header" --> api["Django REST API"]
    api --> db[("Postgres 17<br/>pgvector + full-text")]
    api -- "embeddings" --> emb["Gemini<br/>gemini-embedding-2"]
    api -- "replies" --> llm["Gemini<br/>gemini-3.5-flash-lite"]
```

| Part | Responsibility |
| --- | --- |
| `frontend/` | Pages for chat, history, companies, login and sign-up. Vite passes `/api` to Django in development, so there is no CORS. |
| `accounts/` | Sign-up, login, logout and token expiry |
| `companies/` | Companies, guideline versions, and the rule that agents only reach their own companies (`companies_for(user)`) |
| `retrieval/` | Splitting guidelines into chunks, embeddings, keyword and vector search, the retrieval benchmark |
| `assistant/` | Conversations, the AI reply pipeline, the quote check, the reply evaluation and the demo seed |

## Uploading guidelines

A company is created with its first guidelines file; replacing the file adds a
new version and keeps the old one for past chats.

```mermaid
flowchart TD
    A[".txt file uploaded"] --> B{"Valid?<br/>.txt, UTF-8, not empty, ≤ 10 MB"}
    B -- no --> X["400 with the reason under the field"]
    B -- yes --> C["Split into chunks<br/>headings first, packed to ~500 tokens"]
    C --> D["Embed chunks with Gemini<br/>batches of 100, 4 at a time,<br/>paced under the rate limit"]
    D -- "embedding fails" --> Y["503, nothing saved"]
    D --> E["One transaction:<br/>lock the company, save version N+1,<br/>insert chunks, fill the full-text field"]
    E --> F["201 with the updated company"]
```

- Splitting and embedding happen **before** the transaction, so a slow upload
  never holds a database lock.
- A 10 MB file makes about 6,000 chunks and took 3 min 22 s on Gemini's Tier 1
  limits; the request stays open until then
  ([decision 7](decisions.md#7-chunking-headings-first-packed-to-500-tokens)).
- Code: `companies/services.py` (`add_guideline`, `save_guideline`),
  `retrieval/chunking.py`, `retrieval/indexing.py`, `retrieval/embedders.py`.

## Answering a message

```mermaid
flowchart TD
    A["POST /api/chat/"] --> B{"Company is the agent's?<br/>Conversation is the agent's<br/>and for that company?"}
    B -- no --> X["404 or 400"]
    B -- yes --> C["Save the message as pending,<br/>linked to the latest guidelines version"]
    C --> D["Earlier replies in the chat<br/>(newest 50, within 20,000 tokens)"]
    D --> E["Choose what the AI reads<br/>whole file or top 12 chunks"]
    E --> F["Ask Gemini for a structured reply<br/>reply, steps, citations, escalation"]
    F --> G{"Quote check and<br/>no claimed actions?"}
    G -- yes --> H["Save as ok, Verified"]
    G -- no --> I["Ask once more, listing the problems"]
    I --> J{"Better or equal?"}
    J -- yes --> K["Keep the retry"]
    J -- no --> L["Keep the first answer"]
    K & L --> M{"Problems left?"}
    M -- no --> H
    M -- yes --> N["Save as ok, Unverified"]
    F -- "AI error or timeout" --> O["Save as failed with the reason<br/>(Retry button in the app)"]
```

- The message is saved **before** the AI is called, so a crash or timeout still
  leaves a record the agent can retry.
- Gemini is asked with medium thinking. If it is overloaded (503), out of time
  (504) or times out, the fallback model `gemini-3.1-flash-lite` is asked.
- If the prompt is too long for the model, the request is rebuilt with half the
  chunks and half the history, and tried once more.
- The endpoint returns 201 even when the AI fails; the exchange's `status` says
  `failed` and the app offers Retry.
- Code: `assistant/views.py`, `assistant/services.py` (`start_exchange`,
  `answer`, `checked_suggestion`), `assistant/llm.py`, `assistant/prompts.py`.

## Choosing what the AI reads

```mermaid
flowchart TD
    A["Guidelines version used by the chat"] --> B{"Estimated tokens<br/>≤ 50,000?"}
    B -- yes --> C["Send the whole file<br/>(the AI sees every rule)"]
    B -- no --> D["Search with the message<br/>plus the previous customer message"]
    D --> E["Top 12 chunks,<br/>put back in document order"]
    C & E --> F["System prompt: rules, then the guidelines"]
```

- The sample files are a few thousand tokens, so they always go in whole. Search
  only runs for large files.
- Follow-ups like "still nothing" are searched together with the previous
  customer message, so the search knows what "it" is.
- Code: `retrieval/context.py` (`build_context`).

## Hybrid search

```mermaid
flowchart LR
    Q["Search text"] --> K["Keyword search<br/>Postgres full-text, words ORed,<br/>English stemming → top 50"]
    Q --> V["Vector search<br/>cosine distance on<br/>Gemini embeddings → top 50"]
    K --> F["Reciprocal rank fusion<br/>score = Σ 1 / (60 + rank)"]
    V --> F
    F --> T["Top 12 chunks"]
    V -. "embedding API down" .-> K
```

- **Vector search** finds paraphrases ("my parcel never turned up" → Shipping).
- **Keyword search** finds exact terms a section uses (MTU, IPv6, ipleak.net,
  backorder).
- **Fusion** rewards chunks both lists agree on. If the query can't be embedded,
  keyword results alone are used.
- Searches are limited to one guideline version and forced to be exact (the
  shared HNSW index is never used for them), so results are complete
  ([decision 9](decisions.md#9-exact-search-within-one-file-not-the-hnsw-index)).
- Code: `retrieval/search.py`. Measured in
  [evaluation.md](evaluation.md#retrieval).

## Checking the reply

```mermaid
flowchart TD
    S["Suggested reply"] --> Q1{"Every quote appears word for word<br/>in the text the AI was sent?"}
    Q1 -- no --> P["Problem"]
    Q1 -- yes --> Q2{"Quotes are guidance,<br/>not a heading or label?"}
    Q2 -- no --> P
    Q2 -- yes --> Q3{"No citations?"}
    Q3 -- "no citations, and it neither<br/>escalates nor asks for details" --> P
    Q3 -- "has citations, or escalates,<br/>or asks for details" --> Q4{"Claims an action is done?<br/>e.g. 'I have refunded you'"}
    Q4 -- yes --> P
    Q4 -- no --> OK["Verified"]
```

- Quotes are compared after normalising spaces, case and curly quotes.
- Code: `assistant/verification.py`.

## Login and access

```mermaid
sequenceDiagram
    participant App as React app
    participant API as Django API
    App->>API: POST /api/auth/login/ (or /register/)
    API-->>App: token + user (name, display name)
    Note over App: token kept in localStorage
    App->>API: any request, Authorization: Token …
    alt token valid (under 7 days old)
        API-->>App: data, filtered to this agent's companies and chats
    else expired, revoked or unknown
        API-->>App: 401
        Note over App: clear the session, back to login<br/>with "Your session expired" or "ended"
    end
```

- Every endpoint except login and sign-up needs a token; a test checks this for
  every URL.
- Every company lookup goes through `companies_for(user)` and every chat lookup
  through `conversations_for(user)`, so another agent's data gives 404.

## Data model

```mermaid
erDiagram
    USER ||--o{ COMPANY : owns
    COMPANY ||--o{ GUIDELINE : "has versions"
    GUIDELINE ||--o{ GUIDELINE_CHUNK : "split into"
    COMPANY ||--o{ CONVERSATION : "chats about"
    USER ||--o{ CONVERSATION : starts
    CONVERSATION ||--o{ EXCHANGE : contains
    GUIDELINE ||--o{ EXCHANGE : "answered from"

    COMPANY {
        string name "unique per owner, any case"
    }
    GUIDELINE {
        int version "1, 2, 3 per company"
    }
    GUIDELINE_CHUNK {
        vector embedding "768 dimensions"
    }
    EXCHANGE {
        string status "pending, ok or failed"
    }
```

| Table | Key fields |
| --- | --- |
| Company | owner, name, description |
| Guideline | company, version, filename, content, token estimate |
| GuidelineChunk | guideline, position, heading, text, embedding (HNSW index), search vector (GIN index) |
| Conversation | company, created by |
| Exchange | conversation, guideline version, customer message, reply, steps, citations, verified, needs escalation, context mode and chunk positions, model, latency, tokens, status, error |

- An exchange keeps the guideline **version** it was answered from, so
  replacing a file never changes past answers.
- A guideline that past chats used can't be deleted on its own; deleting the
  whole company removes everything.

## Frontend

| Area | Built with |
| --- | --- |
| Pages and routing | React Router; every page is one entry in `src/routes.tsx` |
| Server data | TanStack Query; uploads use a small XMLHttpRequest helper for progress |
| UI | shadcn/ui on Radix (components, blocks and its Sidebar), AI Elements for the chat thread, reply and message box, a Base UI combobox for searchable filters, Tailwind v4 |
| Chat page | A sidebar with a company switcher and that company's chats grouped by day ("Show more" loads 20 more); each reply that used search lists the chunks the AI was given |
| History and Companies | Tables with a searchable company filter, 10 rows per page by default (10 to 100), and numbered pages; Companies pages in the browser because the API returns every company |
| State in the URL | `/chat?company=3` or `/chat?conversation=42`, `/history?company=3&page=2&size=50`, so refresh, Back and links keep the view |
| Tests | Vitest, Testing Library, and MSW faking the API at the network level |

Adding a page is a folder in `src/features/` plus one line in `routes.tsx`;
adding an endpoint is one function in `src/api/`.
