import {
  Field,
  FieldDescription,
  FieldError,
  FieldLabel,
} from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { fileSize } from "@/lib/format"

// shadcn's file Input in a Field; browsers also accept a file dropped on it.
export function GuidelinesFileField({
  file,
  error,
  disabled,
  onChange,
}: {
  file: File | null
  error?: string | null
  disabled?: boolean
  onChange: (file: File | null) => void
}) {
  return (
    <Field data-invalid={error ? true : undefined}>
      <FieldLabel htmlFor="guidelines-file">Guidelines file</FieldLabel>
      <Input
        id="guidelines-file"
        type="file"
        accept=".txt,text/plain"
        disabled={disabled}
        aria-invalid={error ? true : undefined}
        onChange={(event) => onChange(event.target.files?.[0] ?? null)}
      />
      <FieldDescription>
        {file
          ? `${file.name} · ${fileSize(file.size)}`
          : "A .txt file up to 10 MB. You can also drop it here."}
      </FieldDescription>
      {error && <FieldError>{error}</FieldError>}
    </Field>
  )
}
