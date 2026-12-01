import { type FormEvent, useEffect, useId, useState } from "react"
import { Link, useNavigate, useParams } from "react-router"

import { AppShell, SessionTime } from "@/components/app-shell"
import { Choices, FormError } from "@/components/form"
import { Button } from "@/components/ui/button"
import { Label } from "@/components/ui/label"
import { errorMessage, type Track } from "@/lib/auth"
import {
  MAX_FEEDBACK,
  type RatingInput,
  SCORE_FIELDS,
  type ScoreKey,
  SUB_FEEDBACK,
  SUB_LEVELS,
  type SubLevel,
  useRate,
} from "@/lib/ratings"
import { label, useOverview } from "@/lib/slots"
import { formatDay, formatMoment } from "@/lib/time"

const LEVELS = ["1", "2", "3", "4", "5"] as const
type Level = (typeof LEVELS)[number]
const OPTIONS = LEVELS.map((value) => ({ value, label: value }))

/**
 * Package G (CS 2), FR-13 and FR-26: four scores from 1 to 5 and written feedback, or "did not
 * show up" without either. Sent once: a rating cannot be changed or deleted (NFR-4), so the page
 * says so before sending. The rules (who, when, what) are checked by the server (validate_rating).
 */
export function RatePage() {
  const id = Number(useParams().id)
  const overview = useOverview()
  const session = overview.data && [...overview.data.past, ...overview.data.upcoming].find((s) => s.id === id)

  return (
    <AppShell title="Rate the session">
      {overview.isPending && <p className="text-muted-foreground">Loading the session…</p>}
      {overview.isError && <p className="text-destructive">{errorMessage(overview.error)}</p>}
      {overview.data && !session && <p>This session was not found. It may have been cancelled.</p>}
      {session && session.rating === "done" && <p>You have rated this session already.</p>}
      {session && session.rating === null && (
        <p>This session cannot be rated: it has not started yet, or the 7 days for rating it are over.</p>
      )}
      {session && session.rating === "open" && (
        <>
          <div className="mb-10 grid gap-1">
            <p className="text-sm text-muted-foreground">{formatDay(session.start)}</p>
            <SessionTime
              start={session.start}
              minutes={session.duration_minutes}
              format={session.format}
              online={session.online}
            />
            <p className="text-sm text-muted-foreground">
              With <span className="font-medium text-foreground">{session.partner.name}</span>
            </p>
          </div>
          <RatingForm
            bookingId={session.id}
            partner={session.partner.name.split(" ")[0]}
            partnerTracks={session.partner.tracks.filter((t): t is Track => Object.hasOwn(SUB_FEEDBACK, t))}
            noShowFrom={session.no_show_from}
          />
        </>
      )}
      <p className="mt-12 text-sm">
        <Link to="/overview" className="underline underline-offset-4">
          Back to the overview
        </Link>
      </p>
    </AppShell>
  )
}

function RatingForm({
  bookingId,
  partner,
  partnerTracks,
  noShowFrom,
}: {
  bookingId: number
  partner: string
  partnerTracks: Track[]
  noShowFrom: string | null
}) {
  // FR-13: feedback per point of one of the partner's tracks, preselected if there is only one.
  const [track, setTrack] = useState<Track | null>(partnerTracks.length === 1 ? partnerTracks[0] : null)
  const [sub, setSub] = useState<Record<string, SubLevel>>({})
  const navigate = useNavigate()
  const rate = useRate(bookingId)
  const [noShow, setNoShow] = useState(false)
  const [confirming, setConfirming] = useState(false) // a no-show costs 2 points: asked once more
  // FR-26: from 15 minutes after the start, and only with a setup both agreed to. The page may be
  // open before that moment, so it unlocks itself then (independent code review).
  const [now, setNow] = useState(() => Date.now())
  const opensAt = noShowFrom === null ? null : Date.parse(noShowFrom)
  useEffect(() => {
    if (opensAt === null || opensAt <= now) return
    // Capped: browsers fire a longer timeout at once (more than about 24.8 days).
    const timer = window.setTimeout(() => setNow(Date.now()), Math.min(opensAt - now + 500, 2 ** 31 - 1))
    return () => window.clearTimeout(timer)
  }, [opensAt, now])
  const noShowOpen = opensAt !== null && now >= opensAt
  const [scores, setScores] = useState<Partial<Record<ScoreKey, Level>>>({})
  const [feedback, setFeedback] = useState("")
  const [missing, setMissing] = useState(false)
  const feedbackId = useId()

  const submit = (event: FormEvent) => {
    event.preventDefault()
    let body: RatingInput = { no_show: true }
    if (noShow && !confirming) {
      setConfirming(true)
      return
    }
    if (!noShow) {
      if (SCORE_FIELDS.some((f) => !scores[f.key])) {
        setMissing(true)
        return
      }
      body = {
        no_show: false,
        ...Object.fromEntries(SCORE_FIELDS.map((f) => [f.key, Number(scores[f.key])])),
        feedback,
        // only with at least one point: a preselected track alone says nothing (code review of FR-13)
        ...(track && Object.keys(sub).length > 0 ? { track, sub_feedback: sub } : {}),
      }
    }
    rate.mutate(body, { onSuccess: () => navigate("/overview?rated", { replace: true }) })
  }

  return (
    <form onSubmit={submit} className="grid max-w-2xl gap-10" noValidate>
      <label
        className={
          noShowOpen
            ? "flex items-start gap-3 rounded-2xl border px-5 py-4"
            : "flex items-start gap-3 rounded-2xl border px-5 py-4 opacity-60"
        }
      >
        <input
          type="checkbox"
          checked={noShow}
          disabled={!noShowOpen}
          onChange={(e) => {
            setNoShow(e.target.checked)
            setConfirming(false)
          }}
          className="mt-1 size-4"
        />
        <span className="grid gap-1">
          <span className="font-medium">{partner} did not show up</span>
          <span className="text-sm text-muted-foreground">
            {noShowFrom === null
              ? "Only possible when you both agreed on the setup and it could take place: without an agreed place or link, or when the video call in Sankt Ready was not available, there was nowhere to come to. You can still rate the session."
              : !noShowOpen
                ? `Possible from ${formatMoment(noShowFrom)}, 15 minutes after the start.`
                : `${partner} gets 2 blacklist points; there are no scores or feedback.`}
          </span>
        </span>
      </label>

      {!noShow && (
        <>
          <p className="-mb-4 text-sm text-muted-foreground">1 = poor, 5 = excellent</p>
          {SCORE_FIELDS.map((field) => (
            <Choices
              key={field.key}
              legend={field.label}
              hint={field.hint}
              options={OPTIONS}
              multiple={false}
              value={scores[field.key] ? [scores[field.key]!] : []}
              onChange={([value]) => {
                setScores((old) => ({ ...old, [field.key]: value }))
                setMissing(false)
              }}
              error={missing && !scores[field.key] ? "Choose from 1 (poor) to 5 (excellent)." : undefined}
            />
          ))}
          {partnerTracks.length > 0 && (
            <SubFeedback
              partner={partner}
              tracks={partnerTracks}
              track={track}
              onTrack={(t) => {
                setTrack(t)
                setSub({})
              }}
              value={sub}
              onChange={setSub}
            />
          )}
          <div className="grid gap-2">
            <Label htmlFor={feedbackId}>Feedback for {partner} (optional)</Label>
            <textarea
              id={feedbackId}
              rows={5}
              maxLength={MAX_FEEDBACK}
              aria-describedby={`${feedbackId}-hint`}
              value={feedback}
              onChange={(e) => setFeedback(e.target.value)}
              className="w-full rounded-xl border border-input bg-background px-4 py-3 text-base outline-none transition-colors placeholder:text-muted-foreground focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 md:text-sm"
            />
            <p id={`${feedbackId}-hint`} className="text-sm text-muted-foreground">
              Only {partner} reads this, like the performance score. Others see the averages of the first three scores,
              from 3 ratings on.
            </p>
          </div>
        </>
      )}

      <div className="grid gap-4">
        <FormError>{rate.isError && errorMessage(rate.error)}</FormError>
        {confirming ? (
          <div role="alert" className="grid gap-3 rounded-2xl bg-destructive/10 px-5 py-4 text-destructive">
            <p className="font-medium">Report {partner} as a no-show?</p>
            <p className="text-sm">
              {partner} gets 2 blacklist points. This cannot be changed or taken back. If you both report each other,
              each of you has one such case in 120 days that does not count.
            </p>
            <span className="flex flex-wrap gap-2">
              <Button type="submit" disabled={rate.isPending}>
                {rate.isPending ? "Sending…" : "Yes, report the no-show"}
              </Button>
              <Button type="button" variant="outline" onClick={() => setConfirming(false)}>
                Back
              </Button>
            </span>
          </div>
        ) : (
          <>
            <p className="text-sm text-muted-foreground">
              A rating cannot be changed or deleted once it is sent. {partner} sees it with the session, so it is not
              anonymous, after rating you too, or 7 days after the session.
            </p>
            <span>
              <Button type="submit" disabled={rate.isPending}>
                {rate.isPending ? "Sending…" : noShow ? "Report the no-show" : "Send the rating"}
              </Button>
            </span>
          </>
        )}
      </div>
    </form>
  )
}

/**
 * FR-13 (issue #36): per point of the partner's target track "Strong", "OK" or "Work on it". Every point is
 * optional; clicking the chosen level again clears it. Only the partner sees it, like the performance score.
 */
function SubFeedback({
  partner,
  tracks,
  track,
  onTrack,
  value,
  onChange,
}: {
  partner: string
  tracks: Track[]
  track: Track | null
  onTrack: (track: Track) => void
  value: Record<string, SubLevel>
  onChange: (value: Record<string, SubLevel>) => void
}) {
  const id = useId()
  return (
    <fieldset className="grid gap-4 rounded-2xl border px-5 py-4">
      <legend className="px-1 text-sm font-medium">How did {partner} do, point by point? (optional)</legend>
      {tracks.length > 1 && (
        <Choices
          legend="For which track"
          hint={`${partner} prepares for more than one.`}
          options={tracks.map((t) => ({ value: t, label: label(t) }))}
          multiple={false}
          value={track ? [track] : []}
          onChange={([t]) => onTrack(t)}
        />
      )}
      {track && (
        <ul className="grid gap-3">
          {SUB_FEEDBACK[track].map((point) => (
            <li key={point.key} className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-sm" id={`${id}-${point.key}`}>
                {point.label}
              </span>
              <span role="group" aria-labelledby={`${id}-${point.key}`} className="flex gap-1">
                {SUB_LEVELS.map((level) => {
                  const on = value[point.key] === level.value
                  return (
                    <button
                      key={level.value}
                      type="button"
                      aria-pressed={on}
                      onClick={() => {
                        const next = { ...value }
                        if (on) delete next[point.key]
                        else next[point.key] = level.value
                        onChange(next)
                      }}
                      className={
                        on
                          ? "rounded-full border border-primary bg-primary px-3 py-1 text-sm text-primary-foreground"
                          : "rounded-full border bg-background px-3 py-1 text-sm hover:bg-muted"
                      }
                    >
                      {level.label}
                    </button>
                  )
                })}
              </span>
            </li>
          ))}
        </ul>
      )}
      <p className="text-sm text-muted-foreground">Only {partner} sees this. Click a chosen level again to clear it.</p>
    </fieldset>
  )
}
