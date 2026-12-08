// shadcn block signup-04, form only: first and last name instead of one name
// field, username instead of email, no terms links. Sizes match the login form.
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
  FieldError,
  FieldGroup,
  FieldLabel,
} from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { Spinner } from "@/components/ui/spinner"

const EMPTY = {
  first_name: "",
  last_name: "",
  username: "",
  password: "",
  confirm: "",
}
type Fields = typeof EMPTY

export function SignupForm({
  className,
  ...props
}: React.ComponentProps<"div">) {
  const { register } = useAuth()
  const [values, setValues] = useState<Fields>(EMPTY)
  const [errors, setErrors] = useState<Partial<Record<keyof Fields, string>>>(
    {}
  )
  const [formError, setFormError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  function field(name: keyof Fields) {
    return {
      id: name,
      value: values[name],
      "aria-invalid": errors[name] ? true : undefined,
      onChange: (event: React.ChangeEvent<HTMLInputElement>) => {
        setValues((v) => ({ ...v, [name]: event.target.value }))
        setErrors((e) => ({ ...e, [name]: undefined }))
      },
    }
  }

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault()
    setFormError(null)
    const missing: typeof errors = {}
    if (!values.first_name.trim()) missing.first_name = "Enter your first name."
    if (!values.last_name.trim()) missing.last_name = "Enter your last name."
    if (!values.username.trim()) missing.username = "Choose a username."
    const weak = passwordProblem(values)
    if (weak) missing.password = weak
    else if (values.confirm !== values.password)
      missing.confirm = "The passwords don't match."
    setErrors(missing)
    if (Object.keys(missing).length) return

    setSubmitting(true)
    try {
      await register({
        first_name: values.first_name,
        last_name: values.last_name,
        username: values.username,
        password: values.password,
      })
    } catch (err) {
      if (err instanceof ApiError && Object.keys(err.fieldErrors).length) {
        const fromServer: typeof errors = {}
        for (const [key, messages] of Object.entries(err.fieldErrors)) {
          fromServer[key as keyof Fields] = messages.join(" ")
        }
        setErrors(fromServer)
      } else {
        setFormError(
          err instanceof ApiError && err.status === 429
            ? "Too many sign-ups. Wait a minute and try again."
            : err instanceof Error
              ? err.message
              : "Something went wrong. Try again."
        )
      }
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
                  Create your account
                </h1>
              </div>
              {formError && (
                <Alert variant="destructive">
                  <AlertDescription>{formError}</AlertDescription>
                </Alert>
              )}
              <Field className="grid grid-cols-2 gap-4">
                <Field data-invalid={errors.first_name ? true : undefined}>
                  <FieldLabel htmlFor="first_name">First name</FieldLabel>
                  <Input
                    className="h-12 text-base"
                    {...field("first_name")}
                    autoComplete="given-name"
                    autoFocus
                  />
                  <FieldError>{errors.first_name}</FieldError>
                </Field>
                <Field data-invalid={errors.last_name ? true : undefined}>
                  <FieldLabel htmlFor="last_name">Last name</FieldLabel>
                  <Input
                    className="h-12 text-base"
                    {...field("last_name")}
                    autoComplete="family-name"
                  />
                  <FieldError>{errors.last_name}</FieldError>
                </Field>
              </Field>
              <Field data-invalid={errors.username ? true : undefined}>
                <FieldLabel htmlFor="username">Username</FieldLabel>
                <Input
                  className="h-12 text-base"
                  {...field("username")}
                  autoComplete="username"
                />
                <FieldError>{errors.username}</FieldError>
              </Field>
              <Field>
                <Field className="grid grid-cols-2 gap-4">
                  <Field data-invalid={errors.password ? true : undefined}>
                    <FieldLabel htmlFor="password">Password</FieldLabel>
                    <Input
                      className="h-12 text-base"
                      {...field("password")}
                      type="password"
                      autoComplete="new-password"
                      onBlur={() => {
                        // Feedback when leaving the field, not while typing.
                        if (!values.password) return
                        const weak = passwordProblem(values)
                        if (weak) setErrors((e) => ({ ...e, password: weak }))
                      }}
                    />
                  </Field>
                  <Field data-invalid={errors.confirm ? true : undefined}>
                    <FieldLabel htmlFor="confirm">Confirm password</FieldLabel>
                    <Input
                      className="h-12 text-base"
                      {...field("confirm")}
                      type="password"
                      autoComplete="new-password"
                    />
                  </Field>
                </Field>
                {errors.password || errors.confirm ? (
                  <FieldError>{errors.password ?? errors.confirm}</FieldError>
                ) : (
                  <FieldDescription>Enter a strong password.</FieldDescription>
                )}
              </Field>
              <Field>
                <Button
                  type="submit"
                  className="h-11 px-6 text-base"
                  disabled={submitting}
                >
                  {submitting && <Spinner />}
                  Create account
                </Button>
                <FieldDescription className="text-center text-base">
                  Already have an account?{" "}
                  <Link
                    to="/login"
                    className="inline-flex min-h-11 items-center"
                  >
                    Log in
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

// The same rules as Django's password validators on the server, checked
// here first so the agent gets the reason without a round trip. The server
// still checks everything, including its list of common passwords.
function passwordProblem(values: Fields): string | null {
  const password = values.password
  if (!password) return "Choose a password."
  if (password.length < 8) return "Use at least 8 characters."
  if (/^\d+$/.test(password))
    return "Use letters or symbols too, not only numbers."
  const lowered = password.toLowerCase()
  const personal = [values.username, values.first_name, values.last_name]
    .map((part) => part.trim().toLowerCase())
    .filter((part) => part.length >= 3)
  if (personal.some((part) => lowered.includes(part)))
    return "Make it less like your name or username."
  return null
}
