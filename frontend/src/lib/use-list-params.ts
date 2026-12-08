import { useSearchParams } from "react-router"

export const PAGE_SIZES = [10, 20, 50, 100] // the API allows up to 100
export const DEFAULT_PAGE_SIZE = 10

type Changes = { company?: number; page?: number; size?: number }

// List pages (History, Companies) keep their company filter, page and page
// size in the URL, e.g. ?company=3&page=2&size=50, so Back and shared links
// return to the same view. Defaults (no company, page 1, 10 rows) are left out.
export function useListParams() {
  const [params, setParams] = useSearchParams()
  const companyId = Number(params.get("company")) || undefined
  const page = Math.max(1, Number(params.get("page")) || 1)
  const requested = Number(params.get("size"))
  const size = PAGE_SIZES.includes(requested) ? requested : DEFAULT_PAGE_SIZE

  function query(changes: Changes) {
    const next = new URLSearchParams(params)
    for (const [key, value] of Object.entries(changes)) {
      const isDefault =
        (key === "page" && value === 1) ||
        (key === "size" && value === DEFAULT_PAGE_SIZE)
      if (!value || isDefault) next.delete(key)
      else next.set(key, String(value))
    }
    return next
  }

  return {
    companyId,
    page,
    size,
    update: (changes: Changes) => setParams(query(changes)),
    hrefFor: (target: number) => `?${query({ page: target })}`,
  }
}
