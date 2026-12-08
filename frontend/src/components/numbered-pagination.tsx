import {
  Pagination,
  PaginationContent,
  PaginationEllipsis,
  PaginationItem,
  PaginationLink,
  PaginationNext,
  PaginationPrevious,
} from "@/components/ui/pagination"
import { cn } from "@/lib/utils"

// shadcn's Pagination with numbered pages: the first and last page, the
// current one with a neighbour each side, and "…" for the gaps. On phones
// it shrinks to Previous, "3 of 40", Next.
export function NumberedPagination({
  page,
  pageCount,
  hrefFor,
  onPageChange,
  className,
}: {
  page: number
  pageCount: number
  // Real links, so pages can be opened in a new tab.
  hrefFor: (page: number) => string
  onPageChange: (page: number) => void
  className?: string
}) {
  if (pageCount <= 1) return null

  function link(target: number) {
    return {
      href: hrefFor(target),
      onClick: (event: React.MouseEvent) => {
        event.preventDefault()
        onPageChange(target)
      },
    }
  }
  const first = page <= 1
  const last = page >= pageCount

  return (
    <Pagination className={cn("mx-0 w-auto", className)}>
      <PaginationContent>
        <PaginationItem>
          <PaginationPrevious
            {...link(page - 1)}
            aria-disabled={first}
            className={cn(first && "pointer-events-none opacity-50")}
          />
        </PaginationItem>
        {pageItems(page, pageCount).map((item, index) => (
          <PaginationItem key={index} className="hidden sm:list-item">
            {item === "…" ? (
              <PaginationEllipsis />
            ) : (
              <PaginationLink {...link(item)} isActive={item === page}>
                {item}
              </PaginationLink>
            )}
          </PaginationItem>
        ))}
        <PaginationItem className="px-2 text-sm text-muted-foreground sm:hidden">
          {page} of {pageCount}
        </PaginationItem>
        <PaginationItem>
          <PaginationNext
            {...link(page + 1)}
            aria-disabled={last}
            className={cn(last && "pointer-events-none opacity-50")}
          />
        </PaginationItem>
      </PaginationContent>
    </Pagination>
  )
}

// pageItems(3, 40) -> [1, 2, 3, 4, 5, "…", 40]
// pageItems(20, 40) -> [1, "…", 19, 20, 21, "…", 40]
// Always 7 slots once there are more than 7 pages, so the bar doesn't jump.
export function pageItems(page: number, pageCount: number): (number | "…")[] {
  if (pageCount <= 7) {
    return Array.from({ length: pageCount }, (_, index) => index + 1)
  }
  if (page <= 4) return [1, 2, 3, 4, 5, "…", pageCount]
  if (page >= pageCount - 3) {
    return [
      1,
      "…",
      ...Array.from({ length: 5 }, (_, index) => pageCount - 4 + index),
    ]
  }
  return [1, "…", page - 1, page, page + 1, "…", pageCount]
}
