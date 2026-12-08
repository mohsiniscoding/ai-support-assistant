import { render } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { MemoryRouter } from "react-router"

import { App } from "@/App"
import { makeQueryClient, Providers } from "@/Providers"

// Render the whole app at a URL, with a fresh cache and no retries.
export function renderApp(path = "/") {
  const queryClient = makeQueryClient()
  queryClient.setDefaultOptions({ queries: { retry: false } })
  const user = userEvent.setup()
  const view = render(
    <MemoryRouter initialEntries={[path]}>
      <Providers queryClient={queryClient}>
        <App />
      </Providers>
    </MemoryRouter>
  )
  return { user, ...view }
}
