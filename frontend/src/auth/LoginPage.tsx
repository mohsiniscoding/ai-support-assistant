import { Navigate, useLocation } from "react-router"

import { LoginForm } from "@/components/login-form"
import { useAuth } from "./AuthProvider"

export function LoginPage() {
  const { user } = useAuth()
  const location = useLocation()

  // Back to the page the agent tried to open, or the chat.
  const from = (location.state as { from?: Location } | null)?.from
  if (user) {
    return (
      <Navigate
        to={from?.pathname ? `${from.pathname}${from.search}` : "/chat"}
        replace
      />
    )
  }

  // Page layout from shadcn block login-04.
  return (
    <div className="flex min-h-svh flex-col items-center justify-center bg-muted p-6 md:p-10">
      <div className="w-full max-w-sm md:max-w-md">
        <LoginForm />
      </div>
    </div>
  )
}
