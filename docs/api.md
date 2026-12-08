# API

A JSON API under `/api/`. Every endpoint except login and sign-up needs a
token header:

```
Authorization: Token 9944b09199c62bcf9418ad846dd0e4bbdfc6ee4b
```

- [Conventions](#conventions)
- [Accounts](#accounts)
- [Companies](#companies)
- [Chat](#chat)
- [History](#history)
- [Objects](#objects)

## Conventions

| Topic | Behaviour |
| --- | --- |
| Errors | `{"detail": "…"}` for general errors; `{"field": ["…"]}` for field errors, as DRF sends them |
| Access | Another agent's company, chat or exchange returns **404**, as if it didn't exist |
| Tokens | Expire 7 days after login (`TOKEN_TTL_DAYS`); an expired or revoked token returns **401** |
| Rate limits | Login 10/min, sign-up 5/min, chat and retry 30/min per agent (`CHAT_RATE_LIMIT`); over the limit returns **429** |
| Slashes | URLs end with `/` |

## Accounts

### `POST /api/auth/register/`

Create an agent and log them in. Open, no token.

```json
{"first_name": "Emma", "last_name": "Clarke", "username": "emma", "password": "…"}
```

**201**: `{"token": "…", "user": User}`. **400**: field errors, such as
`{"username": ["This username is taken."]}` (compared ignoring case) or
Django's password rules.

### `POST /api/auth/login/`

```json
{"username": "emma", "password": "password!1"}
```

**200**: `{"token": "…", "user": User}`. **400**: wrong username or password
(the same answer for an inactive account).

### `POST /api/auth/logout/`

Deletes the token. **204**.

### `GET /api/auth/me/`

**200**: the logged-in [User](#user).

## Companies

### `GET /api/companies/`

The agent's own companies, sorted by name. **200**: a list of
[Company](#company).

### `POST /api/companies/`

Create a company with its first guidelines file. `multipart/form-data`:

| Field | Required | Rules |
| --- | --- | --- |
| `name` | yes | Unique among this agent's companies, ignoring case |
| `description` | no | |
| `file` | yes | `.txt`, UTF-8, not empty, at most 10 MB (`MAX_GUIDELINE_BYTES`) |

**201**: the [Company](#company). **400**: field errors. **503**:
`{"detail": "Couldn't index the guidelines. Please try again."}` when
embedding fails; nothing is saved.

The request returns after the file is indexed: a second or two for the sample
files, a few minutes for 10 MB.

### `GET /api/companies/{id}/` and `PATCH /api/companies/{id}/`

Read, or change `name` and `description`. **200**: the [Company](#company).

### `POST /api/companies/{id}/guidelines/`

Upload a new guidelines version (`multipart/form-data`, field `file`, same
rules). Earlier versions stay with the chats that used them. **201**: the
[Company](#company) with the new version.

## Chat

### `POST /api/chat/`

Send a customer message and get the suggested reply.

```json
{"company_id": 3, "message": "My parcel hasn't arrived.", "conversation_id": 42}
```

Leave out `conversation_id` to start a new chat. The message is at most
10,000 characters.

**201**:

```json
{"conversation_id": 42, "exchange": Exchange}
```

The response is **201 even when the AI fails**: the exchange is saved with
`"status": "failed"` and an `error`, so the app can offer Retry. **400**: no
guidelines for the company, or a conversation that belongs to another company.
**404**: another agent's company or conversation.

### `POST /api/exchanges/{id}/retry/`

Ask again for a failed exchange, with the guidelines version it used.
**200**: `{"conversation_id": 42, "exchange": Exchange}`. **409**: the
exchange isn't failed.

## History

### `GET /api/conversations/?company={id}&page={n}&page_size={n}`

The agent's chats, newest activity first. All parameters are optional;
`page_size` is 20 by default and at most 100.

```json
{
  "count": 23,
  "next": "…?page=2",
  "previous": null,
  "results": [
    {
      "id": 42,
      "company": {"id": 3, "name": "Inkwell Books"},
      "preview": "My parcel hasn't arrived.",
      "exchange_count": 2,
      "created_at": "2026-11-28T09:14:03Z",
      "last_activity": "2026-11-28T09:18:40Z"
    }
  ]
}
```

### `GET /api/conversations/{id}/`

One chat with all its exchanges, oldest first: the fields above plus
`"exchanges": [Exchange, …]`.

## Objects

### User

```json
{"id": 7, "username": "emma", "first_name": "Emma", "last_name": "Clarke", "display_name": "Emma Clarke"}
```

`display_name` falls back to the username when no name is set.

### Company

```json
{
  "id": 3,
  "name": "Inkwell Books",
  "description": "Online bookstore",
  "conversation_count": 4,
  "guidelines_filename": "inkwell_books_guidelines.txt",
  "guidelines_version": 2,
  "guidelines_updated_at": "2026-11-28T08:02:11Z"
}
```

`conversation_count` counts only this agent's chats.

### Exchange

```json
{
  "id": 91,
  "status": "ok",
  "error": "",
  "customer_message": "My parcel hasn't arrived.",
  "reply": "Hello [Name], I'm sorry your order is late. I'll check with the courier…",
  "steps": ["Verify order and tracking details in the system.", "…"],
  "citations": [
    {"section": "1. Shipping Issues", "quote": "Contact the courier for status and provide an updated ETA."}
  ],
  "verified": true,
  "needs_escalation": false,
  "context_mode": "full",
  "chunks_used": 3,
  "chunks_total": 3,
  "searched": [],
  "guideline": {"id": 5, "version": 1, "filename": "inkwell_books_guidelines.txt"},
  "model": "gemini-3.5-flash-lite",
  "latency_ms": 3120,
  "created_at": "2026-11-28T09:14:03Z"
}
```

| Field | Meaning |
| --- | --- |
| `status` | `pending` while the AI works, `ok`, or `failed` with an `error` |
| `verified` | Every quote was found in the guidelines and the reply claims no finished actions |
| `context_mode` | `full` (whole file sent) or `retrieved` (searched chunks) |
| `chunks_used`, `chunks_total` | For example 12 of 6,007 when retrieved; all of them when full |
| `searched` | When retrieved, the chunks search sent to the AI, as `{"position", "heading", "text"}`, so the reply can be checked against them; empty when the whole file was sent |
| `model` | The model that answered; the fallback model's name if it was used |
