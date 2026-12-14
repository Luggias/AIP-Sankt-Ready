import { Link } from "react-router"

import esprit from "@/assets/trusted/esprit.png"
import hic from "@/assets/trusted/hic.svg"
import { Alpstein } from "@/components/alpstein"
import { SiteFooter } from "@/components/site-footer"
import { SiteHeader } from "@/components/site-header"
import { Button } from "@/components/ui/button"
import { useMe } from "@/lib/auth"

const steps = [
  {
    title: "Create your profile",
    text: "Upload your CV and we pre-fill your profile. You confirm or change every value yourself.",
  },
  {
    title: "Find a partner",
    text: "Filter by track, interview format and language. You only see people with open slots.",
  },
  {
    title: "Book and agree on the setup",
    text: "Agree on focus, place and preparation. The session is confirmed once you both accept.",
  },
  {
    title: "Rate each other",
    text: "After the session you rate each other. Detailed feedback is visible only to the person it is about.",
  },
]

// Student organisations that use Sankt Ready, shown with their consent (feedback CS 1, 9.12.2026): the
// logos as the organisations gave them, in their own colours, each a link to its website in a new tab;
// `h` evens out their visual weight.
const trustedBy = [
  { name: "esprit St. Gallen", src: esprit, url: "https://espritsg.ch/", h: "h-8 sm:h-10" },
  { name: "HIC", src: hic, url: "https://investment-club.ch/", h: "h-7 sm:h-9" },
]

const tracks = ["Consulting", "Law", "Investment Banking", "Private Equity"]
const formats = ["Case Study", "Technical", "Personal Fit"]

const rules = [
  { what: "Cancelling less than 24 hours before the session", points: "1 point" },
  { what: "Not showing up", points: "2 points" },
  { what: "More than 3 points", points: "suspended for four months" },
]

export function LandingPage() {
  // design review of CS 2: a logged-in student goes on where they left, not to a second profile
  const me = useMe()
  const [to, cta] = me.data?.profile
    ? ["/overview", "Go to your overview"]
    : me.data
      ? ["/onboarding", "Finish your profile"]
      : ["/onboarding", "Create profile"]
  return (
    <div className="min-h-svh">
      <SiteHeader />

      <main>
        <section className="relative mx-2 overflow-hidden rounded-[2rem] bg-[#cfc8e6] sm:mx-4">
          {/* On phones the panorama covers only the lower half, so the Säntis sits below the text. */}
          <Alpstein className="absolute inset-x-0 bottom-0 h-[52%] w-full [mask-image:linear-gradient(to_bottom,transparent,black_20%)] sm:h-full sm:[mask-image:none]" />
          {/* pb: room for the logos at the bottom, so a tall text never runs under them; logged in on a phone
              the hero ends above the links at the bottom, so they do not cover the logos */}
          <div className="hero-copy relative mx-auto flex min-h-[calc(100svh-5rem-var(--tab-bar-space,0rem))] max-w-5xl sm:min-h-[min(84svh,820px)] flex-col items-center px-6 pt-[clamp(4rem,13vh,9rem)] pb-32 text-center text-[#1d1a20] sm:pb-28">
            <h1 className="text-display font-normal text-balance">Practise together before it matters.</h1>
            <p className="mt-6 max-w-xl text-lg leading-relaxed text-pretty text-[#1d1a20]/75">
              Sankt Ready pairs HSG students for mock interviews. Take turns on case, technical or
              fit questions, then give each other honest feedback.
            </p>
            <div className="mt-9 flex flex-col items-center gap-4 sm:flex-row">
              {/* invisible until we know who is here, so the button does not jump (code review CS 2) */}
              <Button
                asChild
                size="lg"
                className={`bg-[#2b1236] text-white hover:bg-[#2b1236]/85 ${me.isPending ? "invisible" : ""}`}
              >
                <Link to={to}>{cta}</Link>
              </Button>
              {me.isSuccess && !me.data && (
                <span className="rounded-full border border-white/60 bg-white/35 px-4 py-2 text-sm backdrop-blur-md">
                  Only with an @student.unisg.ch address
                </span>
              )}
            </div>
          </div>
          {/* over the meadow at the bottom of the panorama, on glass like the chip above (feedback CS 1) */}
          <div className="hero-copy absolute inset-x-0 bottom-5 flex justify-center px-4 sm:bottom-8">
            <div className="flex flex-col items-center gap-2 rounded-[1.5rem] border border-white/60 bg-white/50 px-6 py-3 backdrop-blur-md sm:flex-row sm:gap-8 sm:rounded-full sm:px-8">
              <p id="trusted-title" className="text-sm text-[#1d1a20]/65">
                Trusted by
              </p>
              <ul aria-labelledby="trusted-title" className="flex items-center gap-7 sm:gap-8">
                {trustedBy.map((org) => (
                  <li key={org.name}>
                    <a
                      href={org.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="block rounded-md transition-opacity outline-none hover:opacity-80 focus-visible:ring-[3px] focus-visible:ring-ring/50"
                    >
                      <img src={org.src} alt={org.name} className={`${org.h} w-auto`} />
                    </a>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </section>

        <section
          aria-labelledby="steps-title"
          className="mx-auto max-w-[1200px] px-4 pt-24 pb-20 sm:px-6 lg:pt-32"
        >
          <h2 id="steps-title" className="max-w-lg text-title font-normal">
            How a session works
          </h2>
          <ol className="mt-12 grid gap-x-8 gap-y-10 sm:grid-cols-2 lg:grid-cols-4">
            {steps.map((step, i) => (
              <li key={step.title} className="border-t border-foreground/80 pt-5">
                <span className="text-sm text-muted-foreground tabular-nums">{i + 1}</span>
                <h3 className="mt-6 text-xl font-medium tracking-[-0.02em]">{step.title}</h3>
                <p className="mt-3 leading-relaxed text-muted-foreground">{step.text}</p>
              </li>
            ))}
          </ol>
        </section>

        <section aria-labelledby="tracks-title" className="mx-2 rounded-[2rem] bg-card sm:mx-4">
          <div className="mx-auto grid max-w-[1200px] gap-12 px-4 py-20 sm:px-6 lg:grid-cols-[1fr_1.4fr] lg:py-28">
            <div>
              <h2 id="tracks-title" className="text-title font-normal text-balance">
                For the interviews you are preparing for
              </h2>
              <p className="mt-5 max-w-md leading-relaxed text-muted-foreground">
                Tell us what you are practising for. Search shows you students with the same goal,
                optionally filtered by programme, semester, GPA and internships.
              </p>
            </div>
            <div>
              <ul className="divide-y divide-foreground/15">
                {tracks.map((track) => (
                  <li
                    key={track}
                    className="py-3 text-[clamp(1.75rem,3.4vw,2.6rem)] leading-tight tracking-[-0.035em]"
                  >
                    {track}
                  </li>
                ))}
              </ul>
              <ul className="mt-8 flex flex-wrap gap-2" aria-label="Interview formats">
                {formats.map((format) => (
                  <li key={format} className="rounded-full border bg-background px-4 py-1.5 text-sm">
                    {format}
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </section>

        <section
          aria-labelledby="rules-title"
          className="mx-auto grid max-w-[1200px] gap-12 px-4 py-24 sm:px-6 lg:grid-cols-2 lg:py-32"
        >
          <div>
            <h2 id="rules-title" className="text-title font-normal">
              If you book, you show up.
            </h2>
            <p className="mt-5 max-w-md leading-relaxed text-muted-foreground">
              Mock interviews only work when both people turn up. Late cancellations and no-shows
              earn points. After a suspension you start again from zero.
            </p>
          </div>
          <dl className="self-end">
            {rules.map((rule) => (
              <div
                key={rule.what}
                className="flex items-baseline justify-between gap-6 border-b py-4 first:border-t"
              >
                <dt>{rule.what}</dt>
                <dd className="shrink-0 text-right font-medium">{rule.points}</dd>
              </div>
            ))}
          </dl>
        </section>
      </main>

      <SiteFooter />
    </div>
  )
}
