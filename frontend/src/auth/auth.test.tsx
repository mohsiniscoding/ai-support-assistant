import { screen } from "@testing-library/react"
import { http, HttpResponse } from "msw"
import { describe, expect, it } from "vitest"

import { tokenStore } from "@/api/client"
import { renderApp } from "@/test/render"
import { server, TOKEN } from "@/test/server"

async function logIn(
  user: ReturnType<typeof renderApp>["user"],
  password = "secret"
) {
  await user.type(await screen.findByLabelText("Username"), "agent1")
  await user.type(screen.getByLabelText("Password"), password)
  await user.click(screen.getByRole("button", { name: "Log in" }))
}

describe("login", () => {
  it("sends a logged-out visitor to login, then back to the page they wanted", async () => {
    const { user } = renderApp("/history")
    expect(
      await screen.findByRole("heading", {
        name: "Log in to Support Assistant",
      })
    ).toBeInTheDocument()

    await logIn(user)

    expect(
      await screen.findByRole("heading", { name: "History" })
    ).toBeInTheDocument()
    expect(tokenStore.get()).toBe(TOKEN)
  })

  it("explains a wrong password and too many attempts", async () => {
    const { user } = renderApp("/chat")
    await logIn(user, "wrong")
    expect(
      await screen.findByText("Wrong username or password.")
    ).toBeInTheDocument()

    server.use(
      http.post("*/api/auth/login/", () =>
        HttpResponse.json({ detail: "Request was throttled." }, { status: 429 })
      )
    )
    await user.click(screen.getByRole("button", { name: "Log in" }))
    expect(
      await screen.findByText("Too many attempts. Wait a minute and try again.")
    ).toBeInTheDocument()
    expect(tokenStore.get()).toBeNull()
  })
})

describe("session", () => {
  it("explains a revoked login in plain words", async () => {
    tokenStore.set("revoked-token")
    renderApp("/chat")
    expect(
      await screen.findByText("Your session ended. Log in again.")
    ).toBeInTheDocument()
  })

  it("logs out on a 401 and says why", async () => {
    tokenStore.set(TOKEN)
    server.use(
      http.get("*/api/auth/me/", () =>
        HttpResponse.json(
          { detail: "Your session expired. Log in again." },
          { status: 401 }
        )
      )
    )
    renderApp("/chat")

    expect(
      await screen.findByText("Your session expired. Log in again.")
    ).toBeInTheDocument()
    expect(tokenStore.get()).toBeNull()
  })

  it("keeps a saved login and logs out from the account menu", async () => {
    tokenStore.set(TOKEN)
    const { user } = renderApp("/companies")
    expect(
      await screen.findByRole("heading", { name: "Companies" })
    ).toBeInTheDocument()

    await user.click(screen.getByRole("button", { name: "Account menu" }))
    await user.click(await screen.findByRole("menuitem", { name: "Log out" }))

    expect(await screen.findByLabelText("Username")).toBeInTheDocument()
    expect(tokenStore.get()).toBeNull()
  })
})
