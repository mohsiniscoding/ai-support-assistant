import { api } from "./client"
import type { Conversation, ConversationSummary, Exchange, Page } from "./types"

type ChatResponse = { conversation_id: number; exchange: Exchange }

export const chatApi = {
  // Always 201 once saved; check exchange.status for "failed".
  send: (data: {
    company_id: number
    message: string
    conversation_id?: number
  }) => api<ChatResponse>("/chat/", { method: "POST", body: data }),

  retry: (exchangeId: number) =>
    api<ChatResponse>(`/exchanges/${exchangeId}/retry/`, { method: "POST" }),
}

export const conversationsApi = {
  list: (
    params: { company?: number; page?: number; pageSize?: number } = {}
  ) => {
    const query = new URLSearchParams()
    if (params.company) query.set("company", String(params.company))
    if (params.page && params.page > 1) query.set("page", String(params.page))
    if (params.pageSize) query.set("page_size", String(params.pageSize))
    const suffix = query.size ? `?${query}` : ""
    return api<Page<ConversationSummary>>(`/conversations/${suffix}`)
  },

  get: (id: number) => api<Conversation>(`/conversations/${id}/`),
}
