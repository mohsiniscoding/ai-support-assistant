import { fileSize } from "@/lib/format"

// Same limit as MAX_GUIDELINE_BYTES in the backend settings. Checking here
// saves uploading a file the server would reject.
export const MAX_GUIDELINE_BYTES = 10 * 1024 * 1024

export function guidelinesFileError(file: File | null): string | null {
  if (!file) return "Choose a guidelines file."
  if (!file.name.toLowerCase().endsWith(".txt")) return "Upload a .txt file."
  if (file.size === 0) return "The file is empty."
  if (file.size > MAX_GUIDELINE_BYTES) {
    return `This file is larger than ${fileSize(MAX_GUIDELINE_BYTES)}.`
  }
  return null
}
