import { Check, ChevronDown, Copy, Flag, ShieldAlert } from "lucide-react"
import { Fragment, useState } from "react"
import { toast } from "sonner"

import type { Exchange } from "@/api/types"
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible"
import {
  Message,
  MessageAction,
  MessageContent,
} from "@/components/ai-elements/message"
import {
  Source,
  Sources,
  SourcesContent,
  SourcesTrigger,
} from "@/components/ai-elements/sources"
import {
  Task,
  TaskContent,
  TaskItem,
  TaskTrigger,
} from "@/components/ai-elements/task"
import { plural } from "@/lib/format"

// The AI's answer, in the order the agent works through it:
//   1. anything to watch out for (only when something is off)
//   2. the reply to send, with Copy beside its label
//   3. the steps to take (open on the latest reply, folded on older ones)
//   4. one quiet evidence line: verified, sources (folded), the sections
//      search sent to the AI (folded), how long it took
export function ReplyCard({
  exchange,
  latest = true,
}: {
  exchange: Exchange
  latest?: boolean
}) {
  const [copied, setCopied] = useState(false)
  const [showSearched, setShowSearched] = useState(false)
  const citations = exchange.citations.length
  const searched = exchange.searched.length
  // A reply that only asks the customer something has nothing to cite.
  const asksForDetails = citations === 0 && exchange.steps.length === 0

  async function copy() {
    try {
      await navigator.clipboard.writeText(exchange.reply)
    } catch {
      // Some browsers block the clipboard (permissions, embedded frames).
      return toast.error("Couldn't copy. Select the reply and copy it.")
    }
    toast.success("Reply copied")
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }

  const evidence = [
    exchange.verified && citations > 0 && "✓ Verified",
    exchange.verified && asksForDetails && "Asks for details",
    exchange.model === "fake" && "Demo reply, no AI",
    citations > 0 && (
      <SourcesTrigger
        count={citations}
        className="gap-1 underline-offset-4 hover:text-foreground hover:underline [&[data-state=open]>svg]:rotate-180"
      >
        {plural(citations, "source")}
        <ChevronDown className="size-3.5 transition-transform" />
      </SourcesTrigger>
    ),
    searched > 0 ? (
      // The sections search sent to the AI, to check the reply against.
      <button
        type="button"
        aria-expanded={showSearched}
        title={`${exchange.guideline.filename} v${exchange.guideline.version}`}
        onClick={() => setShowSearched((open) => !open)}
        className="group inline-flex items-center gap-1 underline-offset-4 hover:text-foreground hover:underline"
      >
        {contextLabel(exchange)}
        <ChevronDown className="size-3.5 transition-transform group-aria-expanded:rotate-180" />
      </button>
    ) : (
      <span
        title={`${exchange.guideline.filename} v${exchange.guideline.version}`}
      >
        {contextLabel(exchange)}
      </span>
    ),
    exchange.latency_ms !== null &&
      `${(exchange.latency_ms / 1000).toFixed(1)} s`,
  ].filter(Boolean)

  return (
    <Message from="assistant">
      <MessageContent className="w-full gap-5">
        <h3 className="sr-only">Suggested reply</h3>

        {exchange.needs_escalation && (
          <p className="flex items-start gap-2 font-medium text-amber-700 dark:text-amber-400">
            <Flag className="mt-0.5 size-4 shrink-0" />
            Needs escalation. Hand this to a senior agent after replying.
          </p>
        )}
        {!exchange.verified && (
          <p className="flex items-start gap-2 text-destructive">
            <ShieldAlert className="mt-0.5 size-4 shrink-0" />
            <span>
              <span className="font-medium">Unverified.</span> Some quotes
              couldn't be found in the guidelines. Check the reply before
              sending it.
            </span>
          </p>
        )}

        <section className="flex flex-col gap-1">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-muted-foreground">
              Reply to send
            </span>
            <MessageAction tooltip="Copy reply" onClick={copy}>
              {copied ? <Check /> : <Copy />}
            </MessageAction>
          </div>
          <p className="leading-relaxed break-words whitespace-pre-wrap">
            <WithPlaceholders text={exchange.reply} />
          </p>
        </section>

        {exchange.steps.length > 0 && (
          <Task defaultOpen={latest}>
            <TaskTrigger title={`Your steps (${exchange.steps.length})`}>
              <button
                type="button"
                className="group flex items-center gap-1 text-xs font-medium text-muted-foreground hover:text-foreground"
              >
                Your steps ({exchange.steps.length})
                <ChevronDown className="size-3.5 transition-transform group-data-[state=open]:rotate-180" />
              </button>
            </TaskTrigger>
            {/* Plain numbered lines under the label, without Task's rule. */}
            <TaskContent className="[&>div]:mt-1.5 [&>div]:space-y-1 [&>div]:border-0 [&>div]:pl-0">
              {exchange.steps.map((step, index) => (
                <TaskItem key={index} className="flex gap-2 text-foreground">
                  <span className="text-muted-foreground tabular-nums">
                    {index + 1}.
                  </span>
                  {step}
                </TaskItem>
              ))}
            </TaskContent>
          </Task>
        )}

        <Sources className="mb-0 text-xs text-muted-foreground">
          <div className="flex flex-wrap items-center gap-x-1.5 gap-y-1">
            {evidence.map((item, index) => (
              <Fragment key={index}>
                {index > 0 && <span aria-hidden="true">·</span>}
                {typeof item === "string" ? <span>{item}</span> : item}
              </Fragment>
            ))}
          </div>
          {citations > 0 && (
            <SourcesContent className="mt-3 w-full gap-3">
              {exchange.citations.map((citation, index) => (
                <Source
                  key={index}
                  className="flex flex-col gap-0.5 border-l-2 pl-3"
                >
                  <span className="font-medium text-foreground">
                    {citation.section}
                  </span>
                  <span className="text-sm">“{citation.quote}”</span>
                </Source>
              ))}
            </SourcesContent>
          )}
          {showSearched && (
            <ol className="mt-3 flex flex-col gap-2">
              {exchange.searched.map((chunk) => (
                <li key={chunk.position} className="border-l-2 pl-3">
                  <Collapsible>
                    <CollapsibleTrigger className="group flex w-full items-center gap-1 text-left font-medium text-foreground">
                      <span className="truncate">
                        {chunk.heading || `Chunk ${chunk.position + 1}`}
                      </span>
                      <ChevronDown className="size-3.5 shrink-0 transition-transform group-data-[state=open]:rotate-180" />
                    </CollapsibleTrigger>
                    <CollapsibleContent className="mt-1 text-sm whitespace-pre-wrap">
                      {chunk.text}
                    </CollapsibleContent>
                  </Collapsible>
                </li>
              ))}
            </ol>
          )}
        </Sources>
      </MessageContent>
    </Message>
  )
}

function contextLabel(exchange: Exchange) {
  if (exchange.context_mode === "retrieved") {
    return `${exchange.chunks_used} of ${exchange.chunks_total.toLocaleString()} chunks`
  }
  return "Full guidelines"
}

// Placeholders such as [Date] or [Order number] are left for the agent to
// fill in, so they're highlighted.
function WithPlaceholders({ text }: { text: string }) {
  return text.split(/(\[[^\]\n]{1,40}\])/).map((part, index) =>
    index % 2 === 1 ? (
      <mark
        key={index}
        className="rounded bg-amber-100 px-1 text-amber-900 dark:bg-amber-400/20 dark:text-amber-200"
        title="Fill this in before sending"
      >
        {part}
      </mark>
    ) : (
      part
    )
  )
}
