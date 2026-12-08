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
import { FieldGroup } from "@/components/ui/field"
import { Spinner } from "@/components/ui/spinner"
import { GuidelinesFileField } from "./GuidelinesFileField"
import { guidelinesFileError } from "./guidelinesFile"
import { UploadStatus } from "./UploadStatus"

// Upload a new guidelines version. Old versions stay with past chats.
export function UploadGuidelinesDialog({
  company,
  onClose,
}: {
  company: Company
  onClose: () => void
}) {
  const queryClient = useQueryClient()
  const [file, setFile] = useState<File | null>(null)
  const [fileError, setFileError] = useState<string | null>(null)
  const [progress, setProgress] = useState(0)

  const uploadFile = useMutation({
    mutationFn: () =>
      companiesApi.uploadGuidelines(company.id, file!, setProgress),
    onSuccess: (saved) => {
      queryClient.invalidateQueries({ queryKey: ["companies"] })
      toast.success(`Guidelines updated to version ${saved.guidelines_version}`)
      onClose()
    },
  })

  const serverFileError =
    uploadFile.error instanceof ApiError
      ? (uploadFile.error.fieldErrors.file?.[0] ?? null)
      : null
  const otherError =
    uploadFile.error && !serverFileError ? uploadFile.error.message : null
  const busy = uploadFile.isPending

  function handleSubmit(event: React.FormEvent) {
    event.preventDefault()
    const error = guidelinesFileError(file)
    setFileError(error)
    if (error) return
    setProgress(0)
    uploadFile.mutate()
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
            <DialogTitle>Update guidelines</DialogTitle>
            <DialogDescription>
              {company.name} is on version {company.guidelines_version ?? 0}.
              New chats will use the file you upload; past chats keep the
              version they used.
            </DialogDescription>
          </DialogHeader>
          <FieldGroup>
            {otherError && (
              <Alert variant="destructive">
                <AlertDescription>{otherError}</AlertDescription>
              </Alert>
            )}
            <GuidelinesFileField
              file={file}
              error={fileError ?? serverFileError}
              disabled={busy}
              onChange={(picked) => {
                setFile(picked)
                setFileError(picked ? guidelinesFileError(picked) : null)
                uploadFile.reset()
              }}
            />
            {busy && <UploadStatus progress={progress} />}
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
              Upload new version
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
