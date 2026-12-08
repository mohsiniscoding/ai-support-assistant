import { NumberedPagination } from "@/components/numbered-pagination"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { PAGE_SIZES } from "@/lib/use-list-params"

// The footer under a list table: "Showing 11–20 of 800", Rows per page, and
// numbered pages. Changing the page size goes back to page 1.
export function ListPagination({
  total,
  page,
  size,
  hrefFor,
  onChange,
}: {
  total: number
  page: number
  size: number
  hrefFor: (page: number) => string
  onChange: (changes: { page?: number; size?: number }) => void
}) {
  if (total === 0) return null
  const first = (page - 1) * size + 1
  const last = Math.min(page * size, total)

  return (
    <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3">
      <div className="flex items-center gap-4 text-sm text-muted-foreground">
        <span>
          Showing {first}–{last} of {total.toLocaleString()}
        </span>
        <div className="hidden items-center gap-2 sm:flex">
          <span id="rows-per-page">Rows per page</span>
          <Select
            value={String(size)}
            onValueChange={(value) =>
              onChange({ size: Number(value), page: 1 })
            }
          >
            <SelectTrigger
              size="sm"
              className="w-18 bg-background"
              aria-labelledby="rows-per-page"
            >
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {PAGE_SIZES.map((option) => (
                <SelectItem key={option} value={String(option)}>
                  {option}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
      </div>
      <NumberedPagination
        page={page}
        pageCount={Math.ceil(total / size)}
        hrefFor={hrefFor}
        onPageChange={(target) => onChange({ page: target })}
      />
    </div>
  )
}
