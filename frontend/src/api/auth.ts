import { api } from "./client"
import type { User } from "./types"

export type RegisterData = {
  first_name: string
  last_name: string
  username: string
  password: string
}

export const authApi = {
  login: (username: string, password: string) =>
    api<{ token: string; user: User }>("/auth/login/", {
      method: "POST",
      body: { username, password },
    }),
  register: (data: RegisterData) =>
    api<{ token: string; user: User }>("/auth/register/", {
      method: "POST",
      body: data,
    }),
  logout: () => api<null>("/auth/logout/", { method: "POST" }),
  me: () => api<User>("/auth/me/"),
}
