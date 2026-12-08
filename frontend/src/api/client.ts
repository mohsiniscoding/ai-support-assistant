// Every request to the Django API goes through here: it adds the login
// token, sends JSON, and turns DRF errors into one ApiError.

const TOKEN_KEY = "token"

export const tokenStore = {
  get: () => localStorage.getItem(TOKEN_KEY),
  set: (token: string) => localStorage.setItem(TOKEN_KEY, token),
  clear: () => localStorage.removeItem(TOKEN_KEY),
  key: TOKEN_KEY,
}

type FieldErrors = Record<string, string[]>

export class ApiError extends Error {
  status: number
  fieldErrors: FieldErrors

  constructor(status: number, message: string, fieldErrors: FieldErrors = {}) {
    super(message)
    this.status = status
    this.fieldErrors = fieldErrors
  }
}

// Set by AuthProvider: what to do when a logged-in request gets a 401.
let onUnauthorized: (message: string) => void = () => {}
export function setUnauthorizedHandler(handler: (message: string) => void) {
  onUnauthorized = handler
}

type RequestOptions = {
  method?: "GET" | "POST" | "PATCH" | "DELETE"
  body?: unknown
}

export async function api<T>(
  path: string,
  { method = "GET", body }: RequestOptions = {}
): Promise<T> {
  const token = tokenStore.get()
  const headers: Record<string, string> = { Accept: "application/json" }
  if (token) headers.Authorization = `Token ${token}`

  let payload: BodyInit | undefined
  if (body instanceof FormData) {
    payload = body // the browser sets the multipart Content-Type
  } else if (body !== undefined) {
    headers["Content-Type"] = "application/json"
    payload = JSON.stringify(body)
  }

  let response: Response
  try {
    response = await fetch(apiUrl(path), { method, headers, body: payload })
  } catch {
    throw new ApiError(0, NETWORK_ERROR)
  }

  const data =
    response.status === 204 ? null : await response.json().catch(() => null)
  if (!response.ok) throw failure(response.status, data, token)
  return data as T
}

// fetch can't report upload progress, so file uploads use XMLHttpRequest.
// onProgress gets a fraction from 0 to 1 as the file is sent.
export function upload<T>(
  path: string,
  form: FormData,
  onProgress?: (fraction: number) => void
): Promise<T> {
  const token = tokenStore.get()
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open("POST", apiUrl(path))
    xhr.setRequestHeader("Accept", "application/json")
    if (token) xhr.setRequestHeader("Authorization", `Token ${token}`)
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress?.(event.loaded / event.total)
    }
    xhr.onload = () => {
      let data: unknown = null
      try {
        data = JSON.parse(xhr.responseText)
      } catch {
        // not JSON, e.g. an HTML error page
      }
      if (xhr.status >= 200 && xhr.status < 300) resolve(data as T)
      else reject(failure(xhr.status, data, token))
    }
    xhr.onerror = () => reject(new ApiError(0, NETWORK_ERROR))
    xhr.send(form)
  })
}

const NETWORK_ERROR = "Can't reach the server. Check that it's running."

function apiUrl(path: string) {
  return new URL(`/api${path}`, window.location.origin)
}

function failure(status: number, data: unknown, token: string | null) {
  const error = toApiError(status, data)
  if (status === 401 && token) onUnauthorized(error.message)
  return error
}

// DRF sends {"detail": "..."} or {"field": ["..."], "non_field_errors": [...]}.
function toApiError(status: number, data: unknown): ApiError {
  const body = (data ?? {}) as Record<string, unknown>
  if (typeof body.detail === "string") return new ApiError(status, body.detail)

  const fieldErrors: FieldErrors = {}
  for (const [field, value] of Object.entries(body)) {
    if (Array.isArray(value)) fieldErrors[field] = value.map(String)
  }
  const first =
    fieldErrors.non_field_errors?.[0] ?? Object.values(fieldErrors)[0]?.[0]
  return new ApiError(status, first ?? fallbackMessage(status), fieldErrors)
}

function fallbackMessage(status: number) {
  if (status === 429) return "Too many requests. Wait a minute and try again."
  if (status >= 500) return "Something went wrong on the server. Try again."
  return "The request failed. Try again."
}
