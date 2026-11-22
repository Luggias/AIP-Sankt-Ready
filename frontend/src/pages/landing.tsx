import { Link } from "react-router"

import { Alpstein } from "@/components/alpstein"
import { SiteFooter } from "@/components/site-footer"
import { SiteHeader } from "@/components/site-header"
import { Button } from "@/components/ui/button"

const steps = [
  {
    title: "Profil anlegen",
    text: "Lade deinen CV hoch, wir füllen das Profil vor. Jeden Wert bestätigst oder änderst du selbst.",
  },
  {
    title: "Partner finden",
    text: "Filtere nach Track, Interview-Format und Sprache. Du siehst nur Leute, die freie Termine haben.",
  },
  {
    title: "Termin buchen und abstimmen",
    text: "Ihr einigt euch auf Fokus, Ort und Vorbereitung. Erst wenn beide zustimmen, ist die Session bestätigt.",
  },
  {
    title: "Gegenseitig bewerten",
    text: "Nach der Session bewertet ihr euch. Ausführliches Feedback sieht nur, wer es bekommt.",
  },
]

const tracks = ["Consulting", "Law", "Investment Banking", "Private Equity"]
const formats = ["Case Study", "Technical", "Personal Fit"]

const rules = [
  { what: "Absage weniger als 24 Stunden vor dem Termin", points: "1 Punkt" },
  { what: "Nicht erschienen", points: "2 Punkte" },
  { what: "Mehr als 3 Punkte", points: "ein Semester gesperrt" },
]

export function LandingPage() {
  return (
    <div className="min-h-svh">
      <SiteHeader />

      <main>
        <section className="relative mx-2 overflow-hidden rounded-[2rem] bg-[#cfc8e6] sm:mx-4">
          {/* On phones the panorama covers only the lower half, so the Säntis sits below the text. */}
          <Alpstein className="absolute inset-x-0 bottom-0 h-[52%] w-full [mask-image:linear-gradient(to_bottom,transparent,black_20%)] sm:h-full sm:[mask-image:none]" />
          <div className="hero-copy relative mx-auto flex min-h-[calc(100svh-5rem)] max-w-5xl sm:min-h-[min(84svh,820px)] flex-col items-center px-6 pt-[clamp(4rem,13vh,9rem)] text-center text-[#1d1a20]">
            <h1 className="text-display font-normal text-balance">Üben, bevor es zählt.</h1>
            <p className="mt-6 max-w-xl text-lg leading-relaxed text-pretty text-[#1d1a20]/75">
              Sankt Ready bringt HSG-Studierende für Mock-Interviews zusammen. Ihr übt abwechselnd
              Case, Technical oder Fit und gebt euch danach ehrliches Feedback.
            </p>
            <div className="mt-9 flex flex-col items-center gap-4 sm:flex-row">
              <Button asChild size="lg" className="bg-[#2b1236] text-white hover:bg-[#2b1236]/85">
                <Link to="/onboarding">Profil erstellen</Link>
              </Button>
              <span className="rounded-full border border-white/60 bg-white/35 px-4 py-2 text-sm backdrop-blur-md">
                Nur mit @student.unisg.ch-Adresse
              </span>
            </div>
          </div>
        </section>

        <section
          aria-labelledby="steps-title"
          className="mx-auto max-w-[1200px] px-4 pt-24 pb-20 sm:px-6 lg:pt-32"
        >
          <h2 id="steps-title" className="max-w-lg text-title font-normal">
            So läuft eine Session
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
                Für die Interviews, auf die du dich vorbereitest
              </h2>
              <p className="mt-5 max-w-md leading-relaxed text-muted-foreground">
                Gib an, wofür du übst. Die Suche zeigt dir Studierende mit demselben Ziel, auf Wunsch
                gefiltert nach Studiengang, Semester, Notenschnitt und Praktika.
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
              <ul className="mt-8 flex flex-wrap gap-2" aria-label="Interview-Formate">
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
              Wer zusagt, kommt.
            </h2>
            <p className="mt-5 max-w-md leading-relaxed text-muted-foreground">
              Mock-Interviews funktionieren nur, wenn beide erscheinen. Darum gibt es Punkte für
              kurzfristige Absagen und Nichterscheinen. Nach der Sperre beginnst du wieder bei null.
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
