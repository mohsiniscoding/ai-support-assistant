import { Progress } from "@/components/ui/progress"
import { Spinner } from "@/components/ui/spinner"

// Two stages: the file uploading, then the server indexing it (a 10 MB file
// takes a few minutes to embed). Built from shadcn's Progress and Spinner.
export function UploadStatus({ progress }: { progress: number }) {
  if (progress < 1) {
    return (
      <div className="flex flex-col gap-2" aria-live="polite">
        <div className="flex justify-between text-sm">
          <span>Uploading</span>
          <span className="text-muted-foreground">
            {Math.round(progress * 100)}%
          </span>
        </div>
        <Progress value={progress * 100} />
      </div>
    )
  }
  return (
    <div className="flex items-start gap-2 text-sm" aria-live="polite">
      <Spinner className="mt-0.5" />
      <div>
        <div>Indexing guidelines…</div>
        <div className="text-muted-foreground">
          Large files can take a few minutes. Keep this open.
        </div>
      </div>
    </div>
  )
}
