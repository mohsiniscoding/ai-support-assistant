import { Navigate, Route, Routes } from "react-router"

import { LoginPage } from "@/auth/LoginPage"
import { RequireAuth } from "@/auth/RequireAuth"
import { SignupPage } from "@/auth/SignupPage"
import { AppLayout } from "@/layout/AppLayout"
import { pages } from "@/routes"

export function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/signup" element={<SignupPage />} />
      <Route element={<RequireAuth />}>
        <Route element={<AppLayout />}>
          {pages.map((page) => (
            <Route key={page.path} path={page.path} element={page.element} />
          ))}
          <Route path="*" element={<Navigate to="/chat" replace />} />
        </Route>
      </Route>
    </Routes>
  )
}
