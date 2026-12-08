import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Building2, MessageSquareOff, MessageSquareText } from "lucide-react"
import { useState } from "react"
import { Link, useSearchParams } from "react-router"
import { toast } from "sonner"

import { chatApi, conversationsApi } from "@/api/chat"
import { companiesApi } from "@/api/companies"
import {
  Conversation,
  ConversationContent,
  ConversationEmptyState,
  ConversationScrollButton,
} from "@/components/ai-elements/conversation"
import { Alert, AlertAction, AlertDescription } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty"
import { Separator } from "@/components/ui/separator"
import {
  SidebarInset,
  SidebarProvider,
  SidebarTrigger,
} from "@/components/ui/sidebar"
import { Skeleton } from "@/components/ui/skeleton"
import { timeAgo } from "@/lib/format"
import { ChatSidebar } from "./ChatSidebar"
import { Composer } from "./Composer"
import { ReplyCard } from "./ReplyCard"
import { CustomerMessage, FailedReply, PendingReply } from "./ThreadParts"

// The URL holds the state: /chat?company=3 starts a new chat with that
// company, /chat?conversation=42 continues one.
export function ChatPage() {
  const queryClient = useQueryClient()
  const [params, setParams] = useSearchParams()
  const conversationId = Number(params.get("conversation")) || undefined

  const companies = useQuery({
    queryKey: ["companies"],
    queryFn: companiesApi.list,
  })
  const conversation = useQuery({
    queryKey: ["conversation", conversationId],
    queryFn: () => conversationsApi.get(conversationId!),
    enabled: conversationId !== undefined,
  })
  const companyId =
    conversation.data?.company.id ??
    (Number(params.get("company")) || companies.data?.[0]?.id)
  const company = companies.data?.find((c) => c.id === companyId)

  const [draft, setDraft] = useState("")
  const [pending, setPending] = useState<string | null>(null)

  // Load the updated conversation before dropping the pending bubble, so
  // the thread never flickers empty.
  async function showConversation(id: number) {
    await queryClient.fetchQuery({
      queryKey: ["conversation", id],
      queryFn: () => conversationsApi.get(id),
      staleTime: 0,
    })
    queryClient.invalidateQueries({ queryKey: ["conversations"] })
    queryClient.invalidateQueries({ queryKey: ["companies"] })
  }

  const send = useMutation({
    mutationFn: (message: string) =>
      chatApi.send({
        company_id: companyId!,
        message,
        conversation_id: conversationId,
      }),
    onMutate: (message) => {
      setPending(message)
      setDraft("")
    },
    onSuccess: async ({ conversation_id }) => {
      await showConversation(conversation_id)
      if (conversation_id !== conversationId) {
        setParams({ conversation: String(conversation_id) })
      }
    },
    onError: (error, message) => {
      setDraft(message) // keep what the agent typed
      toast.error(error.message)
    },
    onSettled: () => setPending(null),
  })

  const retry = useMutation({
    mutationFn: chatApi.retry,
    onSuccess: ({ conversation_id }) => showConversation(conversation_id),
    onError: (error) => toast.error(error.message),
  })

  if (companies.isError) {
    return (
      <div className="mx-auto w-full max-w-6xl px-4 py-8">
        <Alert variant="destructive">
          <AlertDescription>{companies.error.message}</AlertDescription>
          <AlertAction>
            <Button
              size="sm"
              variant="outline"
              onClick={() => companies.refetch()}
            >
              Try again
            </Button>
          </AlertAction>
        </Alert>
      </div>
    )
  }

  if (companies.data?.length === 0) {
    return (
      <div className="mx-auto w-full max-w-6xl px-4 py-8">
        <Empty className="border bg-background">
          <EmptyHeader>
            <EmptyMedia variant="icon">
              <Building2 />
            </EmptyMedia>
            <EmptyTitle>Add a company first</EmptyTitle>
            <EmptyDescription>
              The assistant answers from a company's guidelines. Add one to
              start chatting.
            </EmptyDescription>
          </EmptyHeader>
          <EmptyContent>
            <Button asChild>
              <Link to="/companies">Go to companies</Link>
            </Button>
          </EmptyContent>
        </Empty>
      </div>
    )
  }

  const exchanges = conversationId ? (conversation.data?.exchanges ?? []) : []
  // A link to a chat that doesn't exist or belongs to another agent (404).
  const unavailable = conversationId !== undefined && conversation.isError

  return (
    <SidebarProvider className="h-[calc(100svh-var(--header-height))] min-h-0">
      <ChatSidebar
        companies={companies.data ?? []}
        company={company}
        conversationId={conversationId}
        onCompanyChange={(id) => setParams({ company: String(id) })}
      />

      <SidebarInset className="min-h-0">
        <header className="flex items-center gap-2 border-b px-4 py-3">
          <SidebarTrigger className="-ml-1" />
          <Separator orientation="vertical" className="mr-1 h-4!" />
          <div className="min-w-0">
            <h1 className="truncate font-heading text-base font-semibold">
              {conversation.data
                ? conversation.data.preview
                : conversationId
                  ? `Chat #${conversationId}`
                  : "New chat"}
            </h1>
            <p className="truncate text-xs text-muted-foreground">
              {conversation.data
                ? `${conversation.data.company.name} · started ${timeAgo(conversation.data.created_at)} · #${conversation.data.id}`
                : company
                  ? `Replies are based on ${company.name}'s guidelines.`
                  : "Choose a company to start."}
            </p>
          </div>
        </header>

        {unavailable ? (
          <Empty className="m-4 border">
            <EmptyHeader>
              <EmptyMedia variant="icon">
                <MessageSquareOff />
              </EmptyMedia>
              <EmptyTitle>This chat isn't available</EmptyTitle>
              <EmptyDescription>
                It may have been deleted, or it belongs to another agent.
              </EmptyDescription>
            </EmptyHeader>
            <EmptyContent>
              <Button asChild>
                <Link to="/chat">Start a new chat</Link>
              </Button>
            </EmptyContent>
          </Empty>
        ) : (
          <>
            <Conversation>
              <ConversationContent className="mx-auto w-full max-w-3xl gap-10 py-6">
                {conversation.isPending && conversationId !== undefined && (
                  <Skeleton className="h-32 w-full rounded-xl" />
                )}

                {exchanges.length === 0 &&
                  !pending &&
                  !conversation.isFetching && (
                    <ConversationEmptyState
                      className="min-h-64"
                      icon={<MessageSquareText className="size-10" />}
                      title="Paste a customer's message"
                      description="You'll get a suggested reply, the steps to take, and the guideline sections it's based on."
                    />
                  )}

                {exchanges.map((exchange, index) => (
                  <div key={exchange.id} className="flex flex-col gap-4">
                    <CustomerMessage text={exchange.customer_message} />
                    {exchange.status === "ok" ? (
                      <ReplyCard
                        exchange={exchange}
                        latest={index === exchanges.length - 1}
                      />
                    ) : (
                      <FailedReply
                        error={exchange.error || "The reply didn't finish."}
                        retrying={
                          retry.isPending && retry.variables === exchange.id
                        }
                        onRetry={() => retry.mutate(exchange.id)}
                      />
                    )}
                  </div>
                ))}

                {pending && (
                  <div className="flex flex-col gap-4">
                    <CustomerMessage text={pending} />
                    <PendingReply company={company?.name} />
                  </div>
                )}
              </ConversationContent>
              <ConversationScrollButton />
            </Conversation>

            <div className="mx-auto w-full max-w-3xl px-4 pt-2 pb-4">
              <Composer
                value={draft}
                onChange={setDraft}
                onSend={() => send.mutate(draft.trim())}
                sending={send.isPending}
                disabled={!company}
                followUp={exchanges.length > 0}
              />
            </div>
          </>
        )}
      </SidebarInset>
    </SidebarProvider>
  )
}
