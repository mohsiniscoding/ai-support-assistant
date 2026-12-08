import { screen, within } from "@testing-library/react"
import { beforeEach, describe, expect, it } from "vitest"

import { tokenStore } from "@/api/client"
import { renderApp } from "@/test/render"
import { db, makeCompany, TOKEN } from "@/test/server"

function textFile(name = "guidelines.txt", size?: number) {
  const file = new File(["1. Shipping\nContact the courier."], name, {
    type: "text/plain",
  })
  if (size) Object.defineProperty(file, "size", { value: size })
  return file
}

beforeEach(() => tokenStore.set(TOKEN))

describe("companies", () => {
  it("adds a company and shows it in the table", async () => {
    const { user } = renderApp("/companies")
    await user.click(await screen.findByRole("button", { name: "Add company" }))

    const dialog = await screen.findByRole("dialog")
    await user.type(within(dialog).getByLabelText("Name"), "Acme Telecom")
    await user.upload(
      within(dialog).getByLabelText("Guidelines file"),
      textFile()
    )
    await user.click(
      within(dialog).getByRole("button", { name: "Add company" })
    )

    expect(await screen.findByText("Acme Telecom added")).toBeInTheDocument()
    expect(
      await screen.findByRole("row", { name: /Acme Telecom/ })
    ).toBeInTheDocument()
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument()
  })

  it("rejects a file over 10 MB before uploading, and shows a taken name", async () => {
    db.companies = [makeCompany()]
    const { user } = renderApp("/companies")
    await user.click(await screen.findByRole("button", { name: "Add company" }))
    const dialog = await screen.findByRole("dialog")

    await user.upload(
      within(dialog).getByLabelText("Guidelines file"),
      textFile("big.txt", 10 * 1024 * 1024 + 1)
    )
    expect(
      within(dialog).getByText("This file is larger than 10 MB.")
    ).toBeInTheDocument()

    await user.upload(
      within(dialog).getByLabelText("Guidelines file"),
      textFile()
    )
    await user.type(within(dialog).getByLabelText("Name"), "bookshop")
    await user.click(
      within(dialog).getByRole("button", { name: "Add company" })
    )
    expect(
      await within(dialog).findByText(
        "You already have a company with this name."
      )
    ).toBeInTheDocument()
  })

  it("replaces guidelines and shows the new version", async () => {
    db.companies = [makeCompany()]
    const { user } = renderApp("/companies")
    await user.click(
      await screen.findByRole("button", {
        name: "Update guidelines for Bookshop",
      })
    )

    const dialog = await screen.findByRole("dialog")
    await user.upload(
      within(dialog).getByLabelText("Guidelines file"),
      textFile("v2.txt")
    )
    await user.click(
      within(dialog).getByRole("button", { name: "Upload new version" })
    )

    expect(
      await screen.findByText("Guidelines updated to version 2")
    ).toBeInTheDocument()
    expect(await screen.findByText("v2")).toBeInTheDocument()
    expect(screen.getByText("v2.txt")).toBeInTheDocument()
  })

  it("pages through companies 10 at a time and finds one by name", async () => {
    db.companies = Array.from({ length: 25 }, (_, index) =>
      makeCompany({ id: index + 1, name: `Company ${index + 1}` })
    )
    const { user } = renderApp("/companies")

    expect(await screen.findByText("Showing 1–10 of 25")).toBeInTheDocument()
    expect(screen.getByText("25 companies")).toBeInTheDocument()
    await user.click(screen.getByRole("link", { name: "3" }))
    expect(await screen.findByText("Showing 21–25 of 25")).toBeInTheDocument()

    await user.type(screen.getByRole("combobox", { name: "Company" }), "y 7")
    await user.click(await screen.findByRole("option", { name: "Company 7" }))
    expect(await screen.findByText("Showing 1–1 of 1")).toBeInTheDocument()
    expect(screen.getByRole("row", { name: /Company 7/ })).toBeInTheDocument()
    expect(
      screen.getByRole("button", { name: "Edit Company 7" })
    ).toBeInTheDocument()
  })
})
