import { describe, expect, it } from "vitest"

import { pageItems } from "./numbered-pagination"

describe("pageItems", () => {
  it("lists every page when there are 7 or fewer", () => {
    expect(pageItems(1, 3)).toEqual([1, 2, 3])
    expect(pageItems(4, 7)).toEqual([1, 2, 3, 4, 5, 6, 7])
  })

  it("truncates around the current page, always in 7 slots", () => {
    expect(pageItems(1, 40)).toEqual([1, 2, 3, 4, 5, "…", 40])
    expect(pageItems(4, 40)).toEqual([1, 2, 3, 4, 5, "…", 40])
    expect(pageItems(5, 40)).toEqual([1, "…", 4, 5, 6, "…", 40])
    expect(pageItems(20, 40)).toEqual([1, "…", 19, 20, 21, "…", 40])
    expect(pageItems(37, 40)).toEqual([1, "…", 36, 37, 38, 39, 40])
    expect(pageItems(40, 40)).toEqual([1, "…", 36, 37, 38, 39, 40])
  })
})
