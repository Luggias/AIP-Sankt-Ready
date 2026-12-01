/** Entry of call.html, the video call page (ADR-0006); see pages/call.tsx. */
import { StrictMode } from "react"
import { createRoot } from "react-dom/client"

import "./index.css"
import "./call.css"
import "@/lib/reload-from-cache"
import { CallPage } from "@/pages/call"

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <CallPage />
  </StrictMode>,
)
