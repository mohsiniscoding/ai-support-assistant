import { screen } from "@testing-library/react"
import { beforeEach, describe, expect, it } from "vitest"

import { tokenStore } from "@/api/client"
import { renderApp } from "@/test/render"
import { db, makeCompany, makeConversation, TOKEN } from "@/test/server"

const bookshop = makeCompany({ id: 1, name: "Bookshop" })
const vpn = makeCompany({ id: 2, name: "VPN" })

beforeEach(() => {
  tokenStore.set(TOKEN)
  db.companies = [bookshop, vpn]
})

describe("history", () => {
  it("filters by company and pages through results", async () => {
    // 22 Bookshop chats (ids 1-22), then one VPN chat (id 23).
    for (let id = 1; id <= 22; id++)
      db.conversations.push(makeConversation(id, bookshop))
    db.conversations.push(makeConversation(23, vpn, "My VPN keeps dropping"))
    const { user } = renderApp("/history")

    expect(await screen.findByText("Showing 1–10 of 23")).toBeInTheDocument()
    expect(screen.getByText("My VPN keeps dropping")).toBeInTheDocument()

    await user.click(screen.getByRole("link", { name: "Go to next page" }))
    expect(await screen.findByText("Showing 11–20 of 23")).toBeInTheDocument()
    expect(screen.getByText("Question 13")).toBeInTheDocument()

    // Searchable: typing narrows the list to matching companies.
    await user.type(screen.getByRole("combobox", { name: "Company" }), "vp")
    expect(
      screen.queryByRole("option", { name: "Bookshop" })
    ).not.toBeInTheDocument()
    await user.click(await screen.findByRole("option", { name: "VPN" }))
    expect(await screen.findByText("Showing 1–1 of 1")).toBeInTheDocument()
    expect(screen.getByText("My VPN keeps dropping")).toBeInTheDocument()
    expect(screen.queryByText("Question 1")).not.toBeInTheDocument()
  })

  it("opens a chat in the Chat page", async () => {
    db.conversations.push(makeConversation(7, bookshop, "Where is my order?"))
    const { user } = renderApp("/history")

    await user.click(await screen.findByRole("link", { name: /Open chat 7/ }))
    expect(
      await screen.findByRole("heading", { name: "Where is my order?" })
    ).toBeInTheDocument()
    expect(screen.getByLabelText("Customer's next message")).toBeInTheDocument()
  })

  it("numbers the pages and jumps to one", async () => {
    for (let id = 1; id <= 100; id++)
      db.conversations.push(makeConversation(id, bookshop))
    const { user } = renderApp("/history")

    expect(await screen.findByText("Showing 1–10 of 100")).toBeInTheDocument()
    await user.click(screen.getByRole("link", { name: "5" }))
    expect(await screen.findByText("Showing 41–50 of 100")).toBeInTheDocument()
    expect(screen.getByRole("link", { name: "5" })).toHaveAttribute(
      "aria-current",
      "page"
    )
  })

  it("changes how many rows a page shows", async () => {
    for (let id = 1; id <= 60; id++)
      db.conversations.push(makeConversation(id, bookshop))
    const { user } = renderApp("/history")

    expect(await screen.findByText("Showing 1–10 of 60")).toBeInTheDocument()
    await user.click(screen.getByRole("combobox", { name: "Rows per page" }))
    await user.click(await screen.findByRole("option", { name: "50" }))
    expect(await screen.findByText("Showing 1–50 of 60")).toBeInTheDocument()
    expect(screen.getByRole("link", { name: "2" })).toBeInTheDocument()
    expect(screen.queryByRole("link", { name: "3" })).not.toBeInTheDocument()
  })
})
