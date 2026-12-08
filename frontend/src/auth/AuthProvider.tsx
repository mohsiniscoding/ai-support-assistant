import { useQueryClient } from "@tanstack/react-query"
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
} from "react"

import { authApi, type RegisterData } from "@/api/auth"
import { setUnauthorizedHandler, tokenStore } from "@/api/client"
import type { User } from "@/api/types"

type AuthContextValue = {
  user: User | null
  loading: boolean
  // Shown on the login page, e.g. "Your session expired. Log in again."
  notice: string | null
  login: (username: string, password: string) => Promise<void>
  register: (data: RegisterData) => Promise<void>
  logout: () => Promise<void>
}

const AuthContext = createContext<AuthContextValue | null>(null)

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const queryClient = useQueryClient()
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(() => tokenStore.get() !== null)
  const [notice, setNotice] = useState<string | null>(null)

  const clearSession = useCallback(
    (message: string | null) => {
      tokenStore.clear()
      queryClient.clear() // drop the previous agent's cached data
      setUser(null)
      setLoading(false)
      setNotice(message)
    },
    [queryClient]
  )

  // Any 401 on a logged-in request (expired or deleted token) logs out here.
  // DRF says "Invalid token." for a revoked login; keep our own wording, such
  // as "Your session expired. Log in again.", and replace anything else.
  useEffect(
    () =>
      setUnauthorizedHandler((message) =>
        clearSession(
          message.startsWith("Your session")
            ? message
            : "Your session ended. Log in again."
        )
      ),
    [clearSession]
  )

  // A saved token from an earlier visit: check it and load the user.
  useEffect(() => {
    if (!tokenStore.get()) return
    authApi
      .me()
      .then(setUser)
      .catch(() => {}) // a 401 is handled by clearSession above
      .finally(() => setLoading(false))
  }, [])

  // Logging in or out in another tab does the same here.
  useEffect(() => {
    const onStorage = (event: StorageEvent) => {
      if (event.key !== tokenStore.key) return
      if (event.newValue === null) clearSession(null)
      else
        authApi
          .me()
          .then(setUser)
          .catch(() => clearSession(null))
    }
    window.addEventListener("storage", onStorage)
    return () => window.removeEventListener("storage", onStorage)
  }, [clearSession])

  const login = useCallback(async (username: string, password: string) => {
    const { token, user } = await authApi.login(username, password)
    tokenStore.set(token)
    setNotice(null)
    setUser(user)
  }, [])

  const register = useCallback(async (data: RegisterData) => {
    const { token, user } = await authApi.register(data)
    tokenStore.set(token)
    setNotice(null)
    setUser(user)
  }, [])

  const logout = useCallback(async () => {
    try {
      await authApi.logout() // deletes the token on the server
    } finally {
      clearSession(null)
    }
  }, [clearSession])

  return (
    <AuthContext.Provider
      value={{ user, loading, notice, login, register, logout }}
    >
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  const context = useContext(AuthContext)
  if (!context) throw new Error("useAuth must be used inside AuthProvider")
  return context
}
