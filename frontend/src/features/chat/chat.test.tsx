import { screen, within } from "@testing-library/react"
import { beforeEach, describe, expect, it } from "vitest"

import { tokenStore } from "@/api/client"
import { renderApp } from "@/test/render"
import { db, makeCompany, makeConversation, TOKEN } from "@/test/server"

beforeEach(() => {
  tokenStore.set(TOKEN)
  db.companies = [makeCompany()]
})

async function sendMessage(
  user: ReturnType<typeof renderApp>["user"],
  text: string
) {
  await user.type(await screen.findByLabelText("Customer message"), text)
  await user.keyboard("{Enter}")
}

describe("chat", () => {
  it("shows the message at once, then the reply with its sources", async () => {
    const { user } = renderApp("/chat")
    await sendMessage(user, "Where is my order?")

    expect(screen.getByText("Where is my order?")).toBeInTheDocument()
    expect(await screen.findByText("Suggested reply")).toBeInTheDocument()
    expect(screen.getByText("✓ Verified")).toBeInTheDocument()
    expect(
      screen.getByRole("heading", { name: "Where is my order?" })
    ).toBeInTheDocument()

    await user.click(screen.getByRole("button", { name: /1 source/ }))
    expect(
      screen.getByText("“Contact the courier for status.”")
    ).toBeInTheDocument()
  })

  it("offers Retry when the AI fails, and shows the reply after", async () => {
    db.nextReply = { status: "failed", error: "The AI took too long to reply." }
    const { user } = renderApp("/chat")
    await sendMessage(user, "Hello?")

    const failure = await screen.findByRole("alert")
    expect(
      within(failure).getByText("The AI took too long to reply.")
    ).toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: "Retry" }))

    expect(await screen.findByText("Suggested reply")).toBeInTheDocument()
    expect(
      screen.queryByText("The AI took too long to reply.")
    ).not.toBeInTheDocument()
  })

  it("shows no Verified badge on a reply that only asks for details", async () => {
    db.nextReply = {
      reply: "Hello, how can I help you today?",
      citations: [],
      steps: [],
    }
    const { user } = renderApp("/chat")
    await sendMessage(user, "Hi")

    expect(
      await screen.findByText("Hello, how can I help you today?")
    ).toBeInTheDocument()
    expect(screen.queryByText("✓ Verified")).not.toBeInTheDocument()
    expect(screen.getByText("Asks for details")).toBeInTheDocument()
    expect(screen.queryByText("Unverified.")).not.toBeInTheDocument()
  })

  it("explains a chat link that isn't the agent's", async () => {
    const { user } = renderApp("/chat?conversation=999")
    expect(
      await screen.findByText("This chat isn't available")
    ).toBeInTheDocument()
    expect(screen.queryByLabelText("Customer message")).not.toBeInTheDocument()

    await user.click(screen.getByRole("link", { name: "Start a new chat" }))
    expect(
      await screen.findByRole("heading", { name: "New chat" })
    ).toBeInTheDocument()
  })

  it("flags an unverified reply and highlights placeholders to fill in", async () => {
    db.nextReply = { verified: false }
    const { user } = renderApp("/chat")
    await sendMessage(user, "Where is my order?")

    expect(await screen.findByText("Unverified.")).toBeInTheDocument()
    expect(
      screen.getByText(/Some quotes couldn't be found in the guidelines/)
    ).toBeInTheDocument()
    const placeholder = screen.getByText("[Date]")
    expect(placeholder.tagName).toBe("MARK")
  })

  it("lists the company's chats in the sidebar, 20 at a time", async () => {
    const [company] = db.companies
    for (let id = 1; id <= 25; id++) {
      db.conversations.push(makeConversation(id, company))
    }
    const { user } = renderApp("/chat")

    expect(await screen.findByText("Question 25")).toBeInTheDocument()
    expect(screen.queryByText("Question 5")).not.toBeInTheDocument()

    await user.click(screen.getByRole("button", { name: "Show more" }))
    expect(await screen.findByText("Question 5")).toBeInTheDocument()
    expect(
      screen.queryByRole("button", { name: "Show more" })
    ).not.toBeInTheDocument()
  })

  it("shows the sections search sent to the AI, to check the reply", async () => {
    db.nextReply = {
      context_mode: "retrieved",
      chunks_used: 2,
      chunks_total: 6007,
      needs_escalation: true,
      citations: [],
      searched: [
        {
          position: 528,
          heading: "1583. Wrong Item Sent: Audiobooks",
          text: "Offer a replacement.",
        },
        {
          position: 1130,
          heading: "3384. Wrong Item Sent: Pre-Orders",
          text: "Refund the pre-order.",
        },
      ],
    }
    const { user } = renderApp("/chat")
    await sendMessage(user, "Wrong item sent in my order")

    const toggle = await screen.findByRole("button", {
      name: /2 of 6,007 chunks/,
    })
    expect(
      screen.queryByText("1583. Wrong Item Sent: Audiobooks")
    ).not.toBeInTheDocument()
    await user.click(toggle)
    await user.click(
      screen.getByRole("button", { name: "1583. Wrong Item Sent: Audiobooks" })
    )
    expect(screen.getByText("Offer a replacement.")).toBeInTheDocument()
    expect(
      screen.getByText("3384. Wrong Item Sent: Pre-Orders")
    ).toBeInTheDocument()
  })
})
