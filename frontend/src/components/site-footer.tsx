import { Link } from "react-router"

import { Logo } from "@/components/logo"
import { RIDGE } from "@/components/ridge-progress"
import { useMe } from "@/lib/auth"
import { NAV } from "@/lib/nav"
import { cn } from "@/lib/utils"

const LINK =
  "rounded-sm text-white/70 hover:text-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white"

/**
 * On every page except the call, so imprint and privacy policy are always one click away.
 * The band starts with the Alpstein ridge of the onboarding; on the Säntis stands the antenna of the logo.
 */
export function SiteFooter() {
  const me = useMe()

  return (
    <footer className="mt-auto pt-12 sm:pt-16">
      <div aria-hidden="true" className="relative">
        {/* stretched to the full width; the summit dot is HTML, so it stays round */}
        <svg viewBox="0 -22 680 76" preserveAspectRatio="none" className="-mb-px block h-12 w-full sm:h-16">
          <path d={`${RIDGE} L680,54 L0,54 Z`} fill="var(--plum)" />
          <path d="M640,0 V-16" stroke="var(--plum)" strokeWidth={3} vectorEffect="non-scaling-stroke" />
        </svg>
        <span className="absolute top-[6.6%] left-[94.12%] size-2 -translate-1/2 rounded-full bg-[var(--dusk)]" />
      </div>

      <div className="bg-[var(--plum)] text-sm text-white">
        <div className="mx-auto grid max-w-[1200px] gap-8 px-4 pt-6 pb-10 sm:grid-cols-[1.6fr_1fr_1fr] sm:px-6">
          <div>
            <Link to="/" className={cn(LINK, "inline-flex items-center gap-2 text-[1.05rem] font-medium tracking-[-0.02em] text-white")}>
              <Logo className="size-6" />
              Sankt Ready
            </Link>
            <p className="mt-3 max-w-xs leading-relaxed text-white/70">
              Mock interviews between HSG students, for case, technical and fit questions.
            </p>
          </div>
          {/* the app links only for logged-in students; for everybody else they would end at the login */}
          {me.data && (
            <nav aria-label="App">
              <p className="font-medium">Practise</p>
              <ul className="mt-3 space-y-2">
                {NAV.map((item) => (
                  <li key={item.to}>
                    <Link to={item.to} className={LINK}>
                      {item.label}
                    </Link>
                  </li>
                ))}
              </ul>
            </nav>
          )}
          <nav aria-label="Legal" className="sm:col-start-3">
            <p className="font-medium">About</p>
            <ul className="mt-3 space-y-2">
              <li>
                <Link to="/imprint" className={LINK}>
                  Imprint
                </Link>
              </li>
              <li>
                <Link to="/privacy" className={LINK}>
                  Privacy policy
                </Link>
              </li>
            </ul>
          </nav>
        </div>
        <div className="border-t border-white/15">
          <div className="mx-auto flex max-w-[1200px] flex-col gap-2 px-4 py-5 text-white/70 sm:flex-row sm:justify-between sm:px-6">
            <p>
              Sankt Ready is a student project in the course “AI for Programming” at the University of
              St. Gallen. It is not an official HSG service.
            </p>
            <p className="shrink-0">© 2026 Sankt Ready</p>
          </div>
        </div>
      </div>
    </footer>
  )
}
