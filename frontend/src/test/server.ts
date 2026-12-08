// A fake Django API for tests. Responses use the serializers' shapes.
import { http, HttpResponse } from "msw"
import { setupServer } from "msw/node"

import type { Company, Conversation, Exchange } from "@/api/types"

export const agent = {
  id: 1,
  username: "agent1",
  first_name: "Ayesha",
  last_name: "Khan",
  display_name: "Ayesha Khan",
}
export const TOKEN = "test-token"

export const handlers = [
  http.post("*/api/auth/login/", async ({ request }) => {
    const { username, password } = (await request.json()) as Record<
      string,
      string
    >
    if (username === "agent1" && password === "secret") {
      return HttpResponse.json({ token: TOKEN, user: agent })
    }
    return HttpResponse.json(
      { non_field_errors: ["Unable to log in with provided credentials."] },
      { status: 400 }
    )
  }),
  http.get("*/api/auth/me/", ({ request }) =>
    request.headers.get("Authorization") === `Token ${TOKEN}`
      ? HttpResponse.json(agent)
      : HttpResponse.json({ detail: "Invalid token." }, { status: 401 })
  ),
  http.post("*/api/auth/register/", async ({ request }) => {
    const body = (await request.json()) as Record<string, string>
    if (body.username.toLowerCase() === "agent1") {
      return HttpResponse.json(
        { username: ["This username is taken."] },
        { status: 400 }
      )
    }
    return HttpResponse.json(
      {
        token: TOKEN,
        user: {
          id: 2,
          username: body.username,
          first_name: body.first_name,
          last_name: body.last_name,
          display_name: `${body.first_name} ${body.last_name}`,
        },
      },
      { status: 201 }
    )
  }),
  http.post(
    "*/api/auth/logout/",
    () => new HttpResponse(null, { status: 204 })
  ),
]

// Companies the fake API knows; tests can reset or add to it.
export const db = {
  companies: [] as Company[],
  conversations: [] as Conversation[],
  // What the next chat message gets back; tests change it.
  nextReply: {} as Partial<Exchange>,
}

export function makeExchange(overrides: Partial<Exchange> = {}): Exchange {
  return {
    id: 1,
    status: "ok",
    error: "",
    customer_message: "Where is my order?",
    reply: "Hello, I'll check with the courier and update you by [Date].",
    steps: ["Check the tracking", "Contact the courier"],
    citations: [
      {
        section: "1. Shipping Issues",
        quote: "Contact the courier for status.",
      },
    ],
    verified: true,
    needs_escalation: false,
    context_mode: "full",
    chunks_used: 3,
    chunks_total: 3,
    searched: [],
    guideline: { id: 1, version: 1, filename: "bookshop.txt" },
    model: "gemini-test",
    latency_ms: 1200,
    created_at: new Date().toISOString(),
    ...overrides,
  }
}

export function makeCompany(overrides: Partial<Company> = {}): Company {
  return {
    id: 1,
    name: "Bookshop",
    description: "Online bookstore",
    conversation_count: 3,
    guidelines_filename: "bookshop.txt",
    guidelines_version: 1,
    guidelines_updated_at: new Date().toISOString(),
    ...overrides,
  }
}

handlers.push(
  http.get("*/api/companies/", () => HttpResponse.json(db.companies)),
  http.post("*/api/companies/", async ({ request }) => {
    const form = await request.formData()
    const name = String(form.get("name"))
    if (db.companies.some((c) => c.name.toLowerCase() === name.toLowerCase())) {
      return HttpResponse.json(
        { name: ["You already have a company with this name."] },
        { status: 400 }
      )
    }
    const file = form.get("file") as File
    const company = makeCompany({
      id: db.companies.length + 1,
      name,
      description: String(form.get("description")),
      conversation_count: 0,
      guidelines_filename: file.name,
    })
    db.companies.push(company)
    return HttpResponse.json(company, { status: 201 })
  }),
  http.post("*/api/companies/:id/guidelines/", async ({ params, request }) => {
    const company = db.companies.find((c) => c.id === Number(params.id))!
    const file = (await request.formData()).get("file") as File
    company.guidelines_version = (company.guidelines_version ?? 0) + 1
    company.guidelines_filename = file.name
    return HttpResponse.json(company, { status: 201 })
  })
)

export function makeConversation(
  id: number,
  company: Company,
  message = `Question ${id}`
): Conversation {
  return {
    id,
    company: { id: company.id, name: company.name },
    preview: message,
    exchange_count: 1,
    created_at: new Date().toISOString(),
    last_activity: new Date().toISOString(),
    exchanges: [makeExchange({ id, customer_message: message })],
  }
}

let nextExchangeId = 1

handlers.push(
  http.post("*/api/chat/", async ({ request }) => {
    const body = (await request.json()) as {
      company_id: number
      message: string
      conversation_id?: number
    }
    const company = db.companies.find((c) => c.id === body.company_id)!
    let conversation = db.conversations.find(
      (c) => c.id === body.conversation_id
    )
    if (!conversation) {
      conversation = {
        id: db.conversations.length + 1,
        company: { id: company.id, name: company.name },
        preview: body.message,
        exchange_count: 0,
        created_at: new Date().toISOString(),
        last_activity: new Date().toISOString(),
        exchanges: [],
      }
      db.conversations.push(conversation)
    }
    const exchange = makeExchange({
      id: nextExchangeId++,
      customer_message: body.message,
      ...db.nextReply,
    })
    conversation.exchanges.push(exchange)
    conversation.exchange_count += 1
    return HttpResponse.json(
      { conversation_id: conversation.id, exchange },
      { status: 201 }
    )
  }),
  http.post("*/api/exchanges/:id/retry/", ({ params }) => {
    for (const conversation of db.conversations) {
      const exchange = conversation.exchanges.find(
        (e) => e.id === Number(params.id)
      )
      if (exchange) {
        Object.assign(
          exchange,
          makeExchange({
            id: exchange.id,
            customer_message: exchange.customer_message,
          })
        )
        return HttpResponse.json({ conversation_id: conversation.id, exchange })
      }
    }
    return HttpResponse.json({ detail: "Not found." }, { status: 404 })
  }),
  http.get("*/api/conversations/", ({ request }) => {
    // Like the API: newest first, optional company filter, 20 per page.
    const url = new URL(request.url)
    const company = Number(url.searchParams.get("company")) || undefined
    const page = Number(url.searchParams.get("page")) || 1
    const size = Math.min(Number(url.searchParams.get("page_size")) || 20, 100)
    const matching = [...db.conversations]
      .reverse()
      .filter((c) => !company || c.company.id === company)
    return HttpResponse.json({
      count: matching.length,
      next: page * size < matching.length ? `?page=${page + 1}` : null,
      previous: null,
      results: matching.slice((page - 1) * size, page * size),
    })
  }),
  http.get("*/api/conversations/:id/", ({ params }) => {
    const conversation = db.conversations.find(
      (c) => c.id === Number(params.id)
    )
    return conversation
      ? HttpResponse.json(conversation)
      : HttpResponse.json({ detail: "Not found." }, { status: 404 })
  })
)

export const server = setupServer(...handlers)
