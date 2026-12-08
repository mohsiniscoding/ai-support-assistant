// shadcn block login-04, form only: username instead of email; no social
// login or "Forgot password" (the app has neither). Sized for easy use on
// any screen: 48px fields, a 44px button with a 16px label, 44px tap targets.
import { cn } from "cn"
import { MessageSquareText } from "lucide-react"
import { useState } from "react"
import { Link } from "react-router"

import { ApiError } from "@/api/client"
import { useAuth } from "@/auth/AuthProvider"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Card, CardContent } from "@/components/ui/card"
import {
  Field,
  FieldDescription,
  FieldGroup,
  FieldLabel,
} from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { Spinner } from "@/components/ui/spinner"

export function LoginForm({
  className,
  ...props
}: React.ComponentProps<"div">) {
  const { notice, login } = useAuth()
  const [username, setUsername] = useState("")
  const [password, setPassword] = useState("")
  const [error, setError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault()
    setError(null)
    setSubmitting(true)
    try {
      await login(username, password)
    } catch (err) {
      setError(loginError(err))
      setSubmitting(false)
    }
  }

  return (
    <div className={cn("flex flex-col gap-6", className)} {...props}>
      <Card className="animate-in overflow-hidden p-0 duration-500 fade-in-0 slide-in-from-bottom-2 motion-reduce:animate-none">
        <CardContent className="p-0">
          <form onSubmit={handleSubmit} noValidate className="p-6 md:p-10">
            <FieldGroup>
              <div className="flex flex-col gap-2">
                <div className="mb-2 flex items-center gap-2 text-sm font-medium">
                  <span className="flex size-6 items-center justify-center rounded-md bg-primary text-primary-foreground">
                    <MessageSquareText className="size-4" />
                  </span>
                  Support Assistant
                </div>
                <h1 className="font-heading text-2xl font-semibold tracking-tight">
                  Log in to Support Assistant
                </h1>
              </div>
              {(error ?? notice) && (
                <Alert variant="destructive">
                  <AlertDescription>{error ?? notice}</AlertDescription>
                </Alert>
              )}
              <Field>
                <FieldLabel htmlFor="username">Username</FieldLabel>
                <Input
                  id="username"
                  className="h-12 text-base"
                  autoComplete="username"
                  autoFocus
                  required
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                />
              </Field>
              <Field>
                <FieldLabel htmlFor="password">Password</FieldLabel>
                <Input
                  id="password"
                  type="password"
                  className="h-12 text-base"
                  autoComplete="current-password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                />
              </Field>
              <Field>
                <Button
                  type="submit"
                  className="h-11 px-6 text-base"
                  disabled={submitting || !username || !password}
                >
                  {submitting && <Spinner />}
                  Log in
                </Button>
                <FieldDescription className="text-center text-base">
                  Don&apos;t have an account?{" "}
                  <Link
                    to="/signup"
                    className="inline-flex min-h-11 items-center"
                  >
                    Sign up
                  </Link>
                </FieldDescription>
              </Field>
            </FieldGroup>
          </form>
        </CardContent>
      </Card>
    </div>
  )
}

function loginError(error: unknown) {
  if (!(error instanceof ApiError)) return "Something went wrong. Try again."
  if (error.status === 400) return "Wrong username or password."
  if (error.status === 429)
    return "Too many attempts. Wait a minute and try again."
  return error.message
}
