import { MutationCache, QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { StrictMode } from "react"
import { createRoot } from "react-dom/client"
import { createBrowserRouter } from "react-router"
import { RouterProvider } from "react-router/dom"

import "./index.css"
import "@/lib/reload-from-cache"
import { RequireAuth } from "@/components/require-auth"
import { Toaster } from "@/components/toast"
import { forgetUserOnSessionEnd } from "@/lib/auth"
import { escapeLeavesTextFields } from "@/lib/escape-leaves-field"
import { BlacklistPage } from "@/pages/blacklist"
import { CalendarPage } from "@/pages/calendar"
import { FindPage } from "@/pages/find"
import { OverviewPage } from "@/pages/overview"
import { PartnerPage } from "@/pages/partner"
import { PartnersPage } from "@/pages/partners"
import { ProfilePage } from "@/pages/profile"
import { RatePage } from "@/pages/rate"
import { RatingsPage } from "@/pages/ratings"
import { SessionPage } from "@/pages/session"
import { SlotsPage } from "@/pages/slots"
import { ConfirmPage } from "@/pages/confirm"
import { LandingPage } from "@/pages/landing"
import { ImprintPage, PrivacyPage } from "@/pages/legal"
import { LoginPage } from "@/pages/login"
import { LogoutPage } from "@/pages/logout"
import { OnboardingPage } from "@/pages/onboarding"
import { ForgotPasswordPage, ResetPasswordPage } from "@/pages/password"
import { NotFoundPage } from "@/pages/placeholder"

const router = createBrowserRouter([
  // Public (NFR-1): landing, registration, login, the links from e-mails, imprint and privacy policy.
  { path: "/", element: <LandingPage /> },
  { path: "/onboarding", element: <OnboardingPage /> },
  { path: "/confirm", element: <ConfirmPage /> },
  { path: "/login", element: <LoginPage /> },
  { path: "/logout", element: <LogoutPage /> },
  { path: "/forgot-password", element: <ForgotPasswordPage /> },
  { path: "/reset-password", element: <ResetPasswordPage /> },
  { path: "/imprint", element: <ImprintPage /> },
  { path: "/privacy", element: <PrivacyPage /> },
  // Logged in only.
  { path: "/slots", element: <RequireAuth><SlotsPage /></RequireAuth> },
  { path: "/overview", element: <RequireAuth><OverviewPage /></RequireAuth> },
  { path: "/find", element: <RequireAuth><FindPage /></RequireAuth> },
  { path: "/sessions/:id", element: <RequireAuth><SessionPage /></RequireAuth> },
  { path: "/partners", element: <RequireAuth><PartnersPage /></RequireAuth> },
  { path: "/partners/:id", element: <RequireAuth><PartnerPage /></RequireAuth> },
  { path: "/calendar", element: <RequireAuth><CalendarPage /></RequireAuth> },
  { path: "/sessions/:id/rate", element: <RequireAuth><RatePage /></RequireAuth> },
  { path: "/ratings", element: <RequireAuth><RatingsPage /></RequireAuth> },
  { path: "/blacklist", element: <RequireAuth><BlacklistPage /></RequireAuth> },
  { path: "/profile", element: <RequireAuth><ProfilePage /></RequireAuth> },
  { path: "*", element: <NotFoundPage /> },
])

escapeLeavesTextFields()

const queryClient: QueryClient = new QueryClient({
  defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false } },
  queryCache: new QueryCache({ onError: (error) => forgetUserOnSessionEnd(queryClient, error) }),
  mutationCache: new MutationCache({ onError: (error) => forgetUserOnSessionEnd(queryClient, error) }),
})

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
      <Toaster />
    </QueryClientProvider>
  </StrictMode>,
)
