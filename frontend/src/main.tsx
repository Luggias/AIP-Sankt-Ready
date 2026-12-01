import { MutationCache, QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { StrictMode } from "react"
import { createRoot } from "react-dom/client"
import { createBrowserRouter } from "react-router"
import { RouterProvider } from "react-router/dom"

import "./index.css"
import { RequireAuth } from "@/components/require-auth"
import { forgetUserOnSessionEnd } from "@/lib/auth"
import { BlacklistPage } from "@/pages/blacklist"
import { CalendarPage } from "@/pages/calendar"
import { FindPage } from "@/pages/find"
import { OverviewPage } from "@/pages/overview"
import { ProfilePage } from "@/pages/profile"
import { RatePage } from "@/pages/rate"
import { SessionPage } from "@/pages/session"
import { SlotsPage } from "@/pages/slots"
import { ConfirmPage } from "@/pages/confirm"
import { LandingPage } from "@/pages/landing"
import { LoginPage } from "@/pages/login"
import { LogoutPage } from "@/pages/logout"
import { OnboardingPage } from "@/pages/onboarding"
import { ForgotPasswordPage, ResetPasswordPage } from "@/pages/password"
import { NotFoundPage } from "@/pages/placeholder"

// A page restored from the browser's back/forward cache would show the data of a session that may
// have ended (logout on a shared computer, then Back). Load it again, so the server decides
// (security review of the cleanup after #18).
window.addEventListener("pageshow", (event) => {
  if (event.persisted) window.location.reload()
})

const router = createBrowserRouter([
  // Public (NFR-1): landing, registration, login and the links from e-mails.
  { path: "/", element: <LandingPage /> },
  { path: "/onboarding", element: <OnboardingPage /> },
  { path: "/confirm", element: <ConfirmPage /> },
  { path: "/login", element: <LoginPage /> },
  { path: "/logout", element: <LogoutPage /> },
  { path: "/forgot-password", element: <ForgotPasswordPage /> },
  { path: "/reset-password", element: <ResetPasswordPage /> },
  // Logged in only.
  { path: "/slots", element: <RequireAuth><SlotsPage /></RequireAuth> },
  { path: "/overview", element: <RequireAuth><OverviewPage /></RequireAuth> },
  { path: "/find", element: <RequireAuth><FindPage /></RequireAuth> },
  { path: "/sessions/:id", element: <RequireAuth><SessionPage /></RequireAuth> },
  { path: "/calendar", element: <RequireAuth><CalendarPage /></RequireAuth> },
  { path: "/sessions/:id/rate", element: <RequireAuth><RatePage /></RequireAuth> },
  { path: "/blacklist", element: <RequireAuth><BlacklistPage /></RequireAuth> },
  { path: "/profile", element: <RequireAuth><ProfilePage /></RequireAuth> },
  { path: "*", element: <NotFoundPage /> },
])

const queryClient: QueryClient = new QueryClient({
  defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false } },
  queryCache: new QueryCache({ onError: (error) => forgetUserOnSessionEnd(queryClient, error) }),
  mutationCache: new MutationCache({ onError: (error) => forgetUserOnSessionEnd(queryClient, error) }),
})

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  </StrictMode>,
)
