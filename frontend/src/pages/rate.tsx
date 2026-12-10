import { ArrowLeft } from "lucide-react"
import { type FormEvent, useEffect, useId, useRef, useState } from "react"
import { Link, useNavigate, useParams } from "react-router"

import { AppShell, SessionTime } from "@/components/app-shell"
import { Choices, FormError } from "@/components/form"
import { Loading } from "@/components/loading"
import { toast } from "@/components/toast"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Label } from "@/components/ui/label"
import { errorMessage, type Format, type Track } from "@/lib/auth"
import {
  MAX_FEEDBACK,
  performanceOf,
  RATED_FIELDS,
  type RatingInput,
  type ScoreKey,
  type SubPoint,
  type SubSheet,
  formatScore,
  sheetFor,
  useRate,
  useSubSheet,
} from "@/lib/ratings"
import { atStart, firstName, label, trackLabel, useOverview } from "@/lib/slots"
import { formatDay, formatMoment } from "@/lib/time"

const LEVELS = ["1", "2", "3", "4", "5"] as const
type Level = (typeof LEVELS)[number]
const OPTIONS = LEVELS.map((value) => ({ value, label: value }))

/**
 * Package G (CS 2), FR-13 and FR-26: three scores from 1 to 5, the feedback sheet and written feedback, or "did
 * not show up" without either. #53: the performance is the mean of the sheet's scores, so the sheet needs one. Sent once: a rating cannot be changed or deleted (NFR-4), so the page
 * says so before sending. The rules (who, when, what) are checked by the server (validate_rating).
 */
export function RatePage() {
  const id = Number(useParams().id)
  const overview = useOverview()
  const session = overview.data && [...overview.data.past, ...overview.data.upcoming].find((s) => s.id === id)

  return (
    <AppShell title="Rate the session">
      {overview.isPending && <Loading label="Loading the session…" />}
      {overview.isError && <p className="text-destructive">{errorMessage(overview.error)}</p>}
      {overview.data && !session && <p>This session was not found. It may have been cancelled.</p>}
      {session && session.rating === "done" && <p>You have rated this session already.</p>}
      {/* #52 (decision Lukas): a deleted account can only still be reported as a no-show; when that is not
          possible either, the server gives no open rating (design feedback of Lukas, 8.12.2026); its coming
          sessions were cancelled, so a deleted partner here is always a past session */}
      {session && session.rating === null && session.partner.deleted && (
        <p>Your partner deleted their account, so this session can no longer be rated.</p>
      )}
      {session && session.rating === null && !session.partner.deleted && (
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
              track={session.track}
              languages={session.languages}
            />
            <p className="text-sm text-muted-foreground">
              {/* review of #75 by CS 1: never the card when rating, FR-15 rates the session, not the CV */}
              With <span className="font-medium text-foreground">{session.partner.name}</span>
            </p>
          </div>
          <RatingForm
            bookingId={session.id}
            partner={firstName(session.partner.name)}
            format={session.format}
            partnerTracks={session.partner.tracks as Track[]}
            sessionTrack={session.track}
            partnerOtherTrack={session.partner.other_track}
            noShowFrom={session.no_show_from}
            noShowRefusal={session.no_show_refusal}
            partnerDeleted={session.partner.deleted ?? false}
          />
        </>
      )}
      <p className="mt-12 text-sm">
        <Link to="/overview" className="inline-flex items-center gap-1.5 underline underline-offset-4">
          <ArrowLeft aria-hidden className="size-4" />
          Back to the overview
        </Link>
      </p>
    </AppShell>
  )
}

function RatingForm({
  bookingId,
  partner,
  format,
  partnerTracks,
  sessionTrack,
  partnerOtherTrack,
  noShowFrom,
  noShowRefusal,
  partnerDeleted,
}: {
  bookingId: number
  partner: string
  format: Format
  partnerTracks: Track[]
  sessionTrack: Track | null
  partnerOtherTrack?: string | null
  noShowFrom: string | null
  noShowRefusal: string | null // A12: why not, as the server would answer
  partnerDeleted: boolean // #52: only a no-show report is left
}) {
  // FR-13: the feedback sheet, for one of the partner's tracks. Preselected: the session's track
  // (#49) while it is still among them, else the only one (review CS 2 of #59); personal fit has
  // the same criteria for every track and asks for none. #53: without the sheet from the server a
  // rating cannot be sent (it needs a score there); only a no-show can. A partner without tracks
  // (a deleted account, #52) gets every track of the format to choose from, as the server allows.
  const sheetQuery = useSubSheet()
  const sheet = sheetQuery.data
  const ofFormat = sheet ? (Object.keys(sheet.sheets[format] ?? {}) as Track[]) : []
  const tracks = partnerTracks.length ? ofFormat.filter((t) => partnerTracks.includes(t)) : ofFormat
  const fit = format === "personal_fit"
  const [chosen, setTrack] = useState<Track | null>(null)
  const preselected = sessionTrack && tracks.includes(sessionTrack) ? sessionTrack : tracks.length === 1 ? tracks[0] : null
  const track = fit ? null : (chosen ?? preselected)
  const [sub, setSub] = useState<Record<string, SubPoint>>({})
  const navigate = useNavigate()
  const rate = useRate(bookingId)
  const [noShow, setNoShow] = useState(partnerDeleted)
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
  const performance = performanceOf(sub) // #53: what the server will store, shown live
  const feedbackId = useId()

  const submit = (event: FormEvent) => {
    event.preventDefault()
    let body: RatingInput = { no_show: true }
    if (noShow && !confirming) {
      setConfirming(true)
      return
    }
    if (!noShow) {
      if (RATED_FIELDS.some((f) => !scores[f.key]) || performance === null) {
        setMissing(true)
        return
      }
      body = {
        no_show: false,
        ...Object.fromEntries(RATED_FIELDS.map((f) => [f.key, Number(scores[f.key])])),
        feedback,
        ...sheetBody(sub, track),
      }
    }
    rate.mutate(body, {
      onSuccess: () => {
        toast("Rating saved. Thank you.")
        navigate("/overview", { replace: true })
      },
    })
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
        <Checkbox
          checked={noShow}
          disabled={!noShowOpen || partnerDeleted}
          onCheckedChange={(checked) => {
            setNoShow(checked)
            setConfirming(false)
          }}
          className="mt-1"
        />
        <span className="grid gap-1">
          <span className="font-medium">{atStart(partner)} did not show up</span>
          <span className="text-sm text-muted-foreground">
            {noShowFrom === null
              ? (noShowRefusal ??
                "Only possible when you both agreed on the setup and it could take place. You can still rate the session.")
              : !noShowOpen
                ? `Possible from ${formatMoment(noShowFrom)}, 15 minutes after the start.`
                : partnerDeleted
                  ? "Your partner deleted their account: only a no-show can still be reported. The points stay with their address."
                : `${atStart(partner)} gets 2 blacklist points; there are no scores or feedback.`}
          </span>
        </span>
      </label>

      {!noShow && (
        <>
          <p className="-mb-4 text-sm text-muted-foreground">1 = poor, 5 = excellent</p>
          {RATED_FIELDS.map((field) => (
            <Choices
              key={field.key}
              legend={field.label}
              hint={field.hint}
              options={OPTIONS}
              multiple={false}
              value={scores[field.key] ? [scores[field.key]!] : []}
              onChange={([value]) => setScores((old) => ({ ...old, [field.key]: value }))}
              error={missing && !scores[field.key] ? "Choose from 1 (poor) to 5 (excellent)." : undefined}
            />
          ))}
          {sheetQuery.isPending && <p className="text-sm text-muted-foreground">Loading the feedback sheet…</p>}
          {sheetQuery.isError && (
            <p className="text-sm text-destructive">
              The feedback sheet could not be loaded, and a rating needs at least one score in it. Reload the page or
              try again later.
            </p>
          )}
          {sheet && !fit && tracks.length === 0 && (
            <p className="text-sm text-destructive">
              {atStart(partner)} no longer prepares for a track this session has a feedback sheet for, so it cannot be rated
              with scores. You can still report a no-show if it applies.
            </p>
          )}
          {sheet && (fit || tracks.length > 0) && (
            <FeedbackSheet
              sheet={sheet}
              partner={partner}
              format={format}
              tracks={fit ? [] : tracks}
              otherTrack={partnerOtherTrack}
              track={track}
              onTrack={(t) => {
                setTrack(t)
                // criteria both tracks share (synthesis, the general impression) are kept
                const keep = new Set(sheetFor(sheet, format, t))
                setSub((old) => Object.fromEntries(Object.entries(old).filter(([key]) => keep.has(key))))
              }}
              value={sub}
              onChange={setSub}
              performance={performance}
              missing={missing && performance === null}
            />
          )}
          <div className="grid gap-2">
            <Label htmlFor={feedbackId}>Summary for {partner} (optional)</Label>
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
              What went well and what to work on first. Only {partner} reads this, like the performance score and the
              feedback sheet. Others see the averages of the first three scores, from 3 ratings on.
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
              {atStart(partner)} gets 2 blacklist points. This cannot be changed or taken back. If you both report each other,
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
              A rating cannot be changed or deleted once it is sent. {atStart(partner)} sees it with the session, so it is not
              anonymous, after rating you too, or 7 days after the session.
            </p>
            <span>
              <Button
                type="submit"
                disabled={rate.isPending || (partnerDeleted && !noShowOpen) || (!noShow && !sheet)}
              >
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
 * FR-13: what is sent of the sheet. Only criteria with a score or a comment (trimmed, as the server does), and the
 * track only with at least one of them: a preselected track alone says nothing (code review of FR-13).
 */
function sheetBody(sub: Record<string, SubPoint>, track: Track | null): Pick<RatingInput, "track" | "sub_feedback"> {
  const points = Object.fromEntries(
    Object.entries(sub)
      .map(([key, p]) => [key, { score: p.score ?? null, comment: p.comment?.trim() || null }] as const)
      .filter(([, p]) => p.score !== null || p.comment !== null),
  )
  if (Object.keys(points).length === 0) return {}
  return { sub_feedback: points, ...(track ? { track } : {}) }
}

const SCORES = [1, 2, 3, 4, 5]

/**
 * FR-13 (issue #36): the feedback sheet, laid out like the one of a mock interview. Per criterion a score from 1
 * to 5 with what 1, 3 and 5 look like, and a comment behind "Add a comment"; the general impression last. Every
 * criterion is optional; clicking the chosen score again clears it. Only the partner sees it.
 */
function FeedbackSheet({
  sheet,
  partner,
  format,
  tracks,
  otherTrack,
  track,
  onTrack,
  value,
  onChange,
  performance,
  missing,
}: {
  sheet: SubSheet
  partner: string
  format: Format
  tracks: Track[]
  otherTrack?: string | null
  track: Track | null
  onTrack: (track: Track) => void
  value: Record<string, SubPoint>
  onChange: (value: Record<string, SubPoint>) => void
  performance: number | null // #53: the mean of the scores given
  missing: boolean // sent without a score
}) {
  const keys = sheetFor(sheet, format, track)
  const general = keys.filter((key) => sheet.general.includes(key))
  const specific = keys.filter((key) => !sheet.general.includes(key))
  const set = (key: string, point: SubPoint) => onChange({ ...value, [key]: point })
  const row = (key: string) => (
    <Criterion
      key={key}
      criterion={sheet.criteria[key]}
      max={sheet.comment_max}
      value={value[key] ?? {}}
      onChange={(point) => set(key, point)}
    />
  )
  return (
    <fieldset className="grid gap-6 rounded-2xl border px-5 py-4">
      <legend className="px-1 text-sm font-medium">Feedback sheet for {partner}</legend>
      <div className="grid gap-1 text-sm text-muted-foreground">
        <p>
          Score what you saw and add a comment where it helps. Give at least one score: their mean is {partner}'s
          performance. Only {partner} sees this. The scores here measure the level needed for an offer:
        </p>
        <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5">
          {Object.entries(sheet.scale).map(([score, meaning]) => (
            <div key={score} className="contents">
              <dt className="font-medium text-foreground tabular-nums">{score}</dt>
              <dd>{meaning}</dd>
            </div>
          ))}
        </dl>
        <p>Tap a chosen score again to clear it.</p>
      </div>
      {tracks.length > 1 && (
        <Choices
          legend="For which track"
          hint={`${atStart(partner)} prepares for more than one, and the criteria differ. Choose one to see them.`}
          options={tracks.map((t) => ({ value: t, label: trackLabel(t, otherTrack) }))}
          multiple={false}
          value={track ? [track] : []}
          onChange={([t]) => onTrack(t)}
          // review of #70 by CS 1: without a track the sheet shows no points, so say what is missing here
          error={missing && !track ? "Choose a track to see the points." : undefined}
        />
      )}
      {keys.length > 0 && (
        <>
          <section className="grid gap-5">
            <h3 className="text-sm font-medium">{label(format)}</h3>
            {specific.map(row)}
          </section>
          <section className="grid gap-5">
            <h3 className="text-sm font-medium">General impression</h3>
            {general.map(row)}
          </section>
        </>
      )}
      {/* the score is asked for only once points are shown; before that, the track is (review of #70) */}
      <p
        aria-live="polite"
        className={missing && keys.length > 0 ? "text-sm text-destructive" : "text-sm text-muted-foreground"}
      >
        {performance !== null
          ? `Performance: ${formatScore(performance)}, the mean of your scores. Only ${partner} sees it.`
          : missing && keys.length > 0
            ? "Give at least one point of the sheet a score."
            : `Performance: the mean of your scores here, shown once you give one. Only ${partner} sees it.`}
      </p>
    </fieldset>
  )
}

function Criterion({
  criterion,
  max,
  value,
  onChange,
}: {
  criterion: { label: string; low: string; mid: string; high: string }
  max: number
  value: SubPoint
  onChange: (value: SubPoint) => void
}) {
  const id = useId()
  const [open, setOpen] = useState(false)
  // Escape in an empty comment closes it as if it was never opened, and the focus goes back to
  // "Add a comment"; with text, Escape only leaves the field (escape-leaves-field.ts), nothing is
  // lost (decision of Lukas, 10.12.2026).
  const refocus = useRef(false)
  const anchors = [
    [1, criterion.low],
    [3, criterion.mid],
    [5, criterion.high],
  ] as const
  return (
    <div className="grid gap-2">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <span className="text-sm font-medium" id={`${id}-label`}>
          {criterion.label}
        </span>
        <span role="group" aria-labelledby={`${id}-label`} aria-describedby={`${id}-anchors`} className="flex gap-1">
          {SCORES.map((score) => {
            const on = value.score === score
            return (
              <button
                key={score}
                type="button"
                aria-pressed={on}
                aria-label={`${criterion.label}: ${score}`}
                onClick={() => onChange({ ...value, score: on ? null : score })}
                className={
                  on
                    ? "size-9 rounded-full border border-primary bg-primary text-sm text-primary-foreground tabular-nums"
                    : "size-9 rounded-full border bg-background text-sm tabular-nums hover:bg-muted"
                }
              >
                {score}
              </button>
            )
          })}
        </span>
      </div>
      <dl id={`${id}-anchors`} className="grid gap-x-4 gap-y-0.5 text-xs text-muted-foreground sm:grid-cols-3">
        {anchors.map(([score, text]) => (
          <div key={score} className="flex gap-1.5">
            <dt className="font-medium tabular-nums">{score}</dt>
            <dd>{text}</dd>
          </div>
        ))}
      </dl>
      {open || value.comment ? (
        <textarea
          aria-label={`Comment on ${criterion.label}`}
          rows={2}
          maxLength={max}
          autoFocus={open && !value.comment}
          value={value.comment ?? ""}
          onChange={(e) => {
            // open from the first key on: deleting all of a saved comment keeps the field (and the focus)
            setOpen(true)
            onChange({ ...value, comment: e.target.value })
          }}
          onKeyDown={(e) => {
            if (e.key !== "Escape" || e.nativeEvent.isComposing || value.comment?.trim()) return
            e.preventDefault()
            setOpen(false)
            refocus.current = true
            if (value.comment) onChange({ ...value, comment: null })
          }}
          className="w-full rounded-xl border border-input bg-background px-3 py-2 text-base outline-none transition-colors focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 md:text-sm"
        />
      ) : (
        <button
          ref={(button) => {
            if (button && refocus.current) button.focus()
            refocus.current = false
          }}
          type="button"
          onClick={() => setOpen(true)}
          className="justify-self-start text-sm text-muted-foreground underline underline-offset-4 hover:text-foreground"
        >
          Add a comment
        </button>
      )}
    </div>
  )
}
