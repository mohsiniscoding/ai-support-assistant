import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { useState } from "react"

import { ApiError } from "@/api/client"
import { AuthProvider } from "@/auth/AuthProvider"
import { ThemeProvider } from "@/components/theme-provider"
import { Toaster } from "@/components/ui/sonner"
import { TooltipProvider } from "@/components/ui/tooltip"

export function makeQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 30_000,
        // Retry network and server errors once; a 4xx won't change on retry.
        retry: (count, error) =>
          count < 1 && !(error instanceof ApiError && error.status < 500),
      },
    },
  })
}

// Everything the app needs around it. Tests use the same providers with a
// MemoryRouter instead of the BrowserRouter in main.tsx.
export function Providers({
  children,
  queryClient,
}: {
  children: React.ReactNode
  queryClient?: QueryClient
}) {
  const [client] = useState(() => queryClient ?? makeQueryClient())
  return (
    <ThemeProvider>
      <QueryClientProvider client={client}>
        <TooltipProvider>
          <AuthProvider>{children}</AuthProvider>
        </TooltipProvider>
        <Toaster position="bottom-right" />
      </QueryClientProvider>
    </ThemeProvider>
  )
}
