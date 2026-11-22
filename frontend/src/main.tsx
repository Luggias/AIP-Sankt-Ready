import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { StrictMode } from "react"
import { createRoot } from "react-dom/client"
import { createBrowserRouter } from "react-router"
import { RouterProvider } from "react-router/dom"

import "./index.css"
import { LandingPage } from "@/pages/landing"
import { NotFoundPage, PlaceholderPage } from "@/pages/placeholder"

const router = createBrowserRouter([
  { path: "/", element: <LandingPage /> },
  { path: "/login", element: <PlaceholderPage title="Log in" /> },
  { path: "/onboarding", element: <PlaceholderPage title="Create profile" /> },
  { path: "*", element: <NotFoundPage /> },
])

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false } },
})

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  </StrictMode>,
)
