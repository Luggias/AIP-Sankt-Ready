import { Link, useLocation } from "react-router"

import { Logo } from "@/components/logo"
import { RIDGE } from "@/components/ridge-progress"
import { Button } from "@/components/ui/button"
import { useMe } from "@/lib/auth"
import { NAV } from "@/lib/nav"
import { cn } from "@/lib/utils"

const LINK =
  "rounded-sm text-white/70 hover:text-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white"

/**
 * On every page except the call, so imprint and privacy policy are always one click away.
 * A plum band, rounded like the hero of the start page; at the bottom the Alpstein ridge of the
 * onboarding becomes the foot of the mountain that carries the name and the HSG note.
 */
export function SiteFooter() {
  const me = useMe()
  const { pathname } = useLocation()
  // a student goes on where they are and nobody ends at the login; with a profile the button
  // books (the start page sends to the overview instead, which the header already links)
  const [to, cta] = me.data?.profile
    ? ["/find", "Book a mock interview"]
    : me.data
      ? ["/onboarding", "Finish your profile"]
      : ["/onboarding", "Create profile"]

  return (
    <footer data-site-footer className="mt-auto px-2 pt-12 sm:px-4 sm:pt-16">
      <div className="overflow-hidden rounded-t-[2rem] bg-[var(--plum)] text-sm text-white">
        <div className="mx-auto grid max-w-[1200px] gap-8 px-4 pt-10 sm:grid-cols-[1.6fr_1fr_1fr] sm:px-6 sm:pt-12">
          <div>
            <p className="max-w-xs text-2xl leading-tight tracking-[-0.03em] text-balance">
              Practise together before it matters.
            </p>
            {/* hidden while /me loads or failed, so a student never sees "Create profile"; gone on its own page */}
            {to !== pathname && (
              <Button
                asChild
                className={cn(
                  "mt-6 bg-white text-[var(--plum)] hover:bg-white/85 focus-visible:ring-white/70",
                  (me.isPending || me.isError) && "invisible",
                )}
              >
                <Link to={to}>{cta}</Link>
              </Button>
            )}
          </div>
          {/* the app links only for logged-in students; for everybody else they would end at the login */}
          {me.data && (
            <nav aria-labelledby="footer-practise">
              <p id="footer-practise" className="font-medium">
                Practise
              </p>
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
          <nav aria-labelledby="footer-about" className="sm:col-start-3">
            <p id="footer-about" className="font-medium">
              About
            </p>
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

        <div aria-hidden="true" className="relative mt-10">
          {/* stretched to the full width; the summit dot is HTML, so it stays round. Its place is the
              peak of RIDGE (640,0) in this viewBox: 640 / 680 and (0 + 4) / 58 */}
          <svg viewBox="0 -4 680 58" preserveAspectRatio="none" className="-mb-px block h-11 w-full sm:h-14">
            <path d={`${RIDGE} L680,54 L0,54 Z`} fill="var(--plum-deep)" />
            <path d={RIDGE} fill="none" stroke="var(--dusk)" strokeWidth={1.5} vectorEffect="non-scaling-stroke" />
          </svg>
          <span className="absolute top-[6.9%] left-[94.12%] size-2 -translate-1/2 rounded-full bg-[#dcd0f0]" />
        </div>

        <div className="bg-[var(--plum-deep)]">
          <div className="mx-auto flex max-w-[1200px] flex-col gap-3 px-4 pt-2 pb-[calc(1.5rem+var(--tab-bar-space,0rem))] text-white/70 sm:flex-row sm:items-center sm:justify-between sm:gap-6 sm:px-6">
            <Link
              to="/"
              className={cn(LINK, "inline-flex shrink-0 items-center gap-2 text-[1.05rem] font-medium tracking-[-0.02em] text-white")}
            >
              <Logo className="size-6" />
              Sankt Ready
            </Link>
            <p>
              A student project in the course “AI for Programming” at the University of St. Gallen.
              It is not an official HSG service.
            </p>
            <p className="shrink-0">© 2026</p>
          </div>
        </div>
      </div>
    </footer>
  )
}
