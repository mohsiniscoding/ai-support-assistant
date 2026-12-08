import { RotateCcw, TriangleAlert } from "lucide-react"

import {
  Message,
  MessageAction,
  MessageActions,
  MessageContent,
} from "@/components/ai-elements/message"
import { Shimmer } from "@/components/ai-elements/shimmer"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Spinner } from "@/components/ui/spinner"

// The agent pastes the customer's message, so it sits on the agent's side.
export function CustomerMessage({ text }: { text: string }) {
  return (
    <Message from="user">
      <MessageContent className="gap-1">
        <span className="text-xs font-medium text-muted-foreground">
          Customer
        </span>
        <p className="break-words whitespace-pre-wrap">{text}</p>
      </MessageContent>
    </Message>
  )
}

export function PendingReply({ company }: { company?: string }) {
  return (
    <Message from="assistant" aria-live="polite">
      <MessageContent>
        <Shimmer>
          {company
            ? `Reading ${company}'s guidelines…`
            : "Reading the guidelines…"}
        </Shimmer>
      </MessageContent>
    </Message>
  )
}

export function FailedReply({
  error,
  retrying,
  onRetry,
}: {
  error: string
  retrying: boolean
  onRetry?: () => void
}) {
  return (
    <Message from="assistant">
      <Alert variant="destructive">
        <TriangleAlert />
        <AlertTitle>No reply</AlertTitle>
        <AlertDescription>{error}</AlertDescription>
      </Alert>
      {onRetry && (
        <MessageActions>
          <MessageAction
            variant="outline"
            size="sm"
            onClick={onRetry}
            disabled={retrying}
          >
            {retrying ? <Spinner /> : <RotateCcw />} Retry
          </MessageAction>
        </MessageActions>
      )}
    </Message>
  )
}
