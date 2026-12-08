// Shapes returned by the Django API. Keep in step with the serializers.

export type User = {
  id: number
  username: string
  first_name: string
  last_name: string
  // "Mohsin Raza", or the username for accounts without a name
  display_name: string
}

export type Company = {
  id: number
  name: string
  description: string
  conversation_count: number
  guidelines_filename: string | null
  guidelines_version: number | null
  guidelines_updated_at: string | null
}

export type Citation = {
  section: string
  quote: string
}

export type Exchange = {
  id: number
  status: "pending" | "ok" | "failed"
  error: string
  customer_message: string
  reply: string
  steps: string[]
  citations: Citation[]
  verified: boolean
  needs_escalation: boolean
  context_mode: "full" | "retrieved" | ""
  chunks_used: number | null
  chunks_total: number
  // The chunks search sent to the AI; empty when the whole file was sent.
  searched: { position: number; heading: string; text: string }[]
  guideline: { id: number; version: number; filename: string }
  model: string
  latency_ms: number | null
  created_at: string
}

export type ConversationSummary = {
  id: number
  company: { id: number; name: string }
  preview: string
  exchange_count: number
  created_at: string
  last_activity: string
}

export type Conversation = ConversationSummary & {
  exchanges: Exchange[]
}

export type Page<T> = {
  count: number
  next: string | null
  previous: string | null
  results: T[]
}
