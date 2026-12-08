import {
  PromptInput,
  PromptInputBody,
  PromptInputFooter,
  PromptInputSubmit,
  PromptInputTextarea,
  PromptInputTools,
} from "@/components/ai-elements/prompt-input"

const MAX_CHARS = 10_000 // the API's limit

// AI Elements' PromptInput as documented; only our data goes in.
export function Composer({
  value,
  onChange,
  onSend,
  sending,
  disabled,
  followUp,
}: {
  value: string
  onChange: (value: string) => void
  onSend: () => void
  sending: boolean
  // No company to answer for.
  disabled: boolean
  // In a chat, the box asks for the customer's next message.
  followUp: boolean
}) {
  const label = followUp ? "Customer's next message" : "Customer message"

  return (
    <PromptInput
      onSubmit={({ text }) => {
        if (text.trim() && !sending && !disabled) onSend()
      }}
    >
      <PromptInputBody>
        <PromptInputTextarea
          aria-label={label}
          placeholder={`Paste the ${label.toLowerCase()}…`}
          maxLength={MAX_CHARS}
          value={value}
          onChange={(event) => onChange(event.target.value)}
        />
      </PromptInputBody>
      <PromptInputFooter>
        <PromptInputTools>
          {value.length > MAX_CHARS * 0.9 && (
            <span className="px-2 text-xs text-muted-foreground tabular-nums">
              {value.length.toLocaleString()} / {MAX_CHARS.toLocaleString()}
            </span>
          )}
        </PromptInputTools>
        <PromptInputSubmit
          aria-label="Send"
          status={sending ? "submitted" : undefined}
        />
      </PromptInputFooter>
    </PromptInput>
  )
}
