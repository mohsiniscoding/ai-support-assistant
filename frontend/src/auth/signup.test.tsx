import { screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"

import { tokenStore } from "@/api/client"
import { renderApp } from "@/test/render"
import { TOKEN } from "@/test/server"

async function fillSignup(
  user: ReturnType<typeof renderApp>["user"],
  options: { username?: string; password?: string; confirm?: string } = {}
) {
  const { username = "mohsin", password = "blue-river-42" } = options
  const confirm = options.confirm ?? password
  await user.type(await screen.findByLabelText("First name"), "Mohsin")
  await user.type(screen.getByLabelText("Last name"), "Raza")
  await user.type(screen.getByLabelText("Username"), username)
  await user.type(screen.getByLabelText("Password"), password)
  await user.type(screen.getByLabelText("Confirm password"), confirm)
  await user.click(screen.getByRole("button", { name: "Create account" }))
}

describe("sign-up", () => {
  it("is linked from login, creates the account and shows the name", async () => {
    const { user } = renderApp("/login")
    await user.click(await screen.findByRole("link", { name: "Sign up" }))
    await fillSignup(user)

    expect(
      await screen.findByRole("heading", { name: "New chat" })
    ).toBeInTheDocument()
    expect(screen.getByText("Mohsin Raza")).toBeInTheDocument()
    expect(screen.getByText("MR")).toBeInTheDocument()
    expect(tokenStore.get()).toBe(TOKEN)
  })

  it("checks the password before sending it", async () => {
    const { user } = renderApp("/signup")
    await fillSignup(user, { password: "short1" })
    expect(screen.getByText("Use at least 8 characters.")).toBeInTheDocument()

    await user.clear(screen.getByLabelText("Password"))
    await user.type(screen.getByLabelText("Password"), "12345678901")
    await user.click(screen.getByRole("button", { name: "Create account" }))
    expect(
      screen.getByText("Use letters or symbols too, not only numbers.")
    ).toBeInTheDocument()

    await user.clear(screen.getByLabelText("Password"))
    await user.type(screen.getByLabelText("Password"), "mohsin-2026")
    await user.click(screen.getByRole("button", { name: "Create account" }))
    expect(
      screen.getByText("Make it less like your name or username.")
    ).toBeInTheDocument()
    expect(tokenStore.get()).toBeNull()
  })

  it("shows problems under the right fields", async () => {
    const { user } = renderApp("/signup")
    await fillSignup(user, {
      password: "blue-river-42",
      confirm: "something-else",
    })
    expect(screen.getByText("The passwords don't match.")).toBeInTheDocument()

    await user.clear(screen.getByLabelText("Confirm password"))
    await user.clear(screen.getByLabelText("Username"))
    await user.type(screen.getByLabelText("Username"), "Agent1")
    await user.type(screen.getByLabelText("Confirm password"), "blue-river-42")
    await user.click(screen.getByRole("button", { name: "Create account" }))
    expect(
      await screen.findByText("This username is taken.")
    ).toBeInTheDocument()
    expect(tokenStore.get()).toBeNull()
  })
})
