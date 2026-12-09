import type { ReactNode } from "react"

import { Alpstein } from "@/components/alpstein"
import { SiteFooter } from "@/components/site-footer"
import { SiteHeader } from "@/components/site-header"

/**
 * Login, password and confirmation pages: a quiet form column next to a slice of the
 * Alpstein panorama, so every entry point looks like the landing page it came from.
 */
export function AuthLayout({
  title,
  intro,
  children,
}: {
  title: string
  intro?: ReactNode
  children: ReactNode
}) {
  return (
    <div className="flex min-h-svh flex-col">
      <SiteHeader />
      <main className="mx-auto grid w-full max-w-[1200px] flex-1 gap-10 px-4 pt-10 pb-16 sm:px-6 lg:grid-cols-[minmax(0,26rem)_1fr] lg:gap-16 lg:pt-16">
        <div>
          <h1 className="text-title font-normal text-balance">{title}</h1>
          {intro && <p className="mt-4 leading-relaxed text-muted-foreground">{intro}</p>}
          <div className="mt-9">{children}</div>
        </div>
        <div
          aria-hidden="true"
          className="relative hidden overflow-hidden rounded-[2rem] bg-[#cfc8e6] lg:block"
        >
          <Alpstein className="absolute inset-0 size-full" />
        </div>
      </main>
      <SiteFooter />
    </div>
  )
}
