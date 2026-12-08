import { Navigate } from "react-router"

import { SignupForm } from "@/components/signup-form"
import { useAuth } from "./AuthProvider"

export function SignupPage() {
  const { user } = useAuth()
  if (user) return <Navigate to="/chat" replace />

  // Page layout from shadcn block signup-04.
  return (
    <div className="flex min-h-svh flex-col items-center justify-center bg-muted p-6 md:p-10">
      <div className="w-full max-w-sm md:max-w-md">
        <SignupForm />
      </div>
    </div>
  )
}
