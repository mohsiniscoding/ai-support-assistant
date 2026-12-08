import { useMutation, useQueryClient } from "@tanstack/react-query"
import { useState } from "react"
import { toast } from "sonner"

import { ApiError } from "@/api/client"
import { companiesApi } from "@/api/companies"
import type { Company } from "@/api/types"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import {
  Field,
  FieldError,
  FieldGroup,
  FieldLabel,
} from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { Spinner } from "@/components/ui/spinner"
import { Textarea } from "@/components/ui/textarea"
import { GuidelinesFileField } from "./GuidelinesFileField"
import { guidelinesFileError } from "./guidelinesFile"
import { UploadStatus } from "./UploadStatus"

// Add a company (with its first guidelines file) or edit one's details.
export function CompanyFormDialog({
  company,
  onClose,
}: {
  company?: Company
  onClose: () => void
}) {
  const isEdit = company !== undefined
  const queryClient = useQueryClient()
  const [name, setName] = useState(company?.name ?? "")
  const [description, setDescription] = useState(company?.description ?? "")
  const [file, setFile] = useState<File | null>(null)
  const [localErrors, setLocalErrors] = useState<Record<string, string | null>>(
    {}
  )
  const [progress, setProgress] = useState(0)

  const save = useMutation({
    mutationFn: () =>
      isEdit
        ? companiesApi.update(company.id, { name, description })
        : companiesApi.create({ name, description, file: file! }, setProgress),
    onSuccess: (saved) => {
      queryClient.invalidateQueries({ queryKey: ["companies"] })
      toast.success(isEdit ? "Changes saved" : `${saved.name} added`)
      onClose()
    },
  })

  const serverErrors =
    save.error instanceof ApiError ? save.error.fieldErrors : {}
  const errorFor = (field: string) =>
    localErrors[field] ?? serverErrors[field]?.[0] ?? null
  const otherError =
    save.error && !["name", "description", "file"].some((f) => serverErrors[f])
      ? save.error.message
      : null
  const busy = save.isPending

  function handleSubmit(event: React.FormEvent) {
    event.preventDefault()
    const errors = {
      name: name.trim() ? null : "Enter a company name.",
      file: isEdit ? null : guidelinesFileError(file),
    }
    setLocalErrors(errors)
    if (errors.name || errors.file) return
    setProgress(0)
    save.mutate()
  }

  return (
    <Dialog open onOpenChange={(open) => !open && !busy && onClose()}>
      <DialogContent showCloseButton={!busy} className="sm:max-w-md">
        <form
          onSubmit={handleSubmit}
          noValidate
          className="flex flex-col gap-6"
        >
          <DialogHeader>
            <DialogTitle>{isEdit ? "Edit company" : "Add company"}</DialogTitle>
            <DialogDescription>
              The assistant answers only from this company's guidelines.
            </DialogDescription>
          </DialogHeader>
          <FieldGroup>
            {otherError && (
              <Alert variant="destructive">
                <AlertDescription>{otherError}</AlertDescription>
              </Alert>
            )}
            <Field data-invalid={errorFor("name") ? true : undefined}>
              <FieldLabel htmlFor="company-name">Name</FieldLabel>
              <Input
                id="company-name"
                value={name}
                disabled={busy}
                autoFocus
                aria-invalid={errorFor("name") ? true : undefined}
                onChange={(e) => {
                  setName(e.target.value)
                  setLocalErrors((errors) => ({ ...errors, name: null }))
                  save.reset()
                }}
              />
              {errorFor("name") && <FieldError>{errorFor("name")}</FieldError>}
            </Field>
            <Field data-invalid={errorFor("description") ? true : undefined}>
              <FieldLabel htmlFor="company-description">
                Description (optional)
              </FieldLabel>
              <Textarea
                id="company-description"
                value={description}
                disabled={busy}
                placeholder="Online bookstore"
                onChange={(e) => setDescription(e.target.value)}
              />
              {errorFor("description") && (
                <FieldError>{errorFor("description")}</FieldError>
              )}
            </Field>
            {!isEdit && (
              <GuidelinesFileField
                file={file}
                error={errorFor("file")}
                disabled={busy}
                onChange={(picked) => {
                  setFile(picked)
                  setLocalErrors((errors) => ({
                    ...errors,
                    file: picked ? guidelinesFileError(picked) : null,
                  }))
                  save.reset()
                }}
              />
            )}
            {busy && !isEdit && <UploadStatus progress={progress} />}
          </FieldGroup>
          <DialogFooter>
            <Button
              type="button"
              variant="outline"
              disabled={busy}
              onClick={onClose}
            >
              Cancel
            </Button>
            <Button type="submit" disabled={busy}>
              {busy && <Spinner />}
              {isEdit ? "Save changes" : "Add company"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
