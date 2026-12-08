import { Link } from "react-router"

import { FORMAT_ICON } from "@/components/icons"
import { formatScore, type ReceivedRating, SCORE_FIELDS, sheetFor, useSubSheet } from "@/lib/ratings"
import { label } from "@/lib/slots"
import { formatShortDate } from "@/lib/time"

/**
 * Package G (CS 2), FR-16: the ratings the student received, newest session first, each with its scores, the
 * feedback sheet and the summary. On the ratings page since #53 (it was on the profile page).
 */
export function ReceivedList({ ratings }: { ratings: ReceivedRating[] }) {
  return ratings.length > 0 ? (
    <ul className="divide-y border-y">
      {ratings.map((r) => (
        <RatingItem key={`${r.session_start}-${r.submitted_at}`} rating={r} />
      ))}
    </ul>
  ) : (
    <p className="text-sm">No ratings yet.</p>
  )
}

/**
 * UI review of CS 2 (decision Lukas, 8.12.2026): one row per session, closed by default. The row shows the session
 * and its four scores; opening it shows the feedback sheet as small meters and the summary.
 */
function RatingItem({ rating }: { rating: ReceivedRating }) {
  const Icon = FORMAT_ICON[rating.format]
  return (
    <li>
      <details>
        <summary className="cursor-pointer py-4">
          {/* the chevron of every summary (index.css) stays first; the row wraps beside it */}
          <span className="grid min-w-0 flex-1 gap-2 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-center">
            <span className="inline-flex items-center gap-2 font-medium">
              <Icon aria-hidden className="size-4 text-muted-foreground" />
              {label(rating.format)}, {formatShortDate(rating.session_start)}
            </span>
            {rating.no_show ? (
              <span className="text-sm text-destructive">Reported as a no-show</span>
            ) : (
              <ScoreChips rating={rating} />
            )}
          </span>
        </summary>
        <div className="grid gap-4 pb-6 pl-[1.375rem]">
          <RatingBody rating={rating} />
        </div>
      </details>
    </li>
  )
}

/** The four scores as small chips; performance with one decimal, the mean of the sheet (#53). */
function ScoreChips({ rating }: { rating: ReceivedRating }) {
  return (
    // spans, not a list: inside <summary> only phrasing content is allowed (code review CS 2)
    <span className="flex flex-wrap gap-1.5">
      {SCORE_FIELDS.map((f) => {
        const value = f.key === "performance" && rating.performance !== null ? formatScore(rating.performance) : rating[f.key]
        return (
          <span key={f.key} className="rounded-full bg-muted px-2.5 py-0.5 text-xs">
            {f.label}{" "}
            {value === null ? (
              <span className="font-medium">
                <span aria-hidden>–</span>
                <span className="sr-only">no score</span>
              </span>
            ) : (
              <span className="font-medium tabular-nums">
                {value}
                <span className="sr-only"> of 5</span>
              </span>
            )}
          </span>
        )
      })}
    </span>
  )
}

function RatingBody({ rating }: { rating: ReceivedRating }) {
  if (rating.no_show)
    return (
      <p className="text-sm">
        <Link to="/blacklist" className="underline underline-offset-4">
          See whether it counts
        </Link>
      </p>
    )
  return (
    <>
      <ReceivedSheet rating={rating} />
      {rating.feedback && (
        <blockquote className="border-l-2 pl-4 text-sm break-words whitespace-pre-line">{rating.feedback}</blockquote>
      )}
    </>
  )
}

/** One rating received: the four scores and the feedback, or the no-show. Used in the overview. */
export function RatingDetails({ rating }: { rating: ReceivedRating }) {
  return rating.no_show ? (
    <p className="font-medium">
      Reported as a no-show.{" "}
      <Link to="/blacklist" className="font-normal underline underline-offset-4">
        See whether it counts
      </Link>
    </p>
  ) : (
    <>
      <ScoreChips rating={rating} />
      <RatingBody rating={rating} />
    </>
  )
}

/**
 * FR-13: the feedback sheet of a rating received, criterion by criterion in the order of the sheet, the general
 * impression last. Comments are shown as plain text with their line breaks.
 */
function ReceivedSheet({ rating }: { rating: ReceivedRating }) {
  const query = useSubSheet()
  const sheet = query.data
  const given = rating.sub_feedback ?? {}
  if (query.isError && Object.keys(given).length > 0)
    return <p className="text-sm text-muted-foreground">The feedback sheet could not be loaded. Try again later.</p>
  const keys = sheet ? sheetFor(sheet, rating.format, rating.track).filter((key) => given[key]) : []
  if (!sheet || keys.length === 0) return null
  return (
    <div className="grid gap-2 text-sm">
      <p className="text-muted-foreground">
        Feedback sheet
        {rating.track && rating.format !== "personal_fit" ? `, for ${label(rating.track)}` : ""}. A 3 means{" "}
        {sheet.scale["3"]}, a 5 {sheet.scale["5"]}.
      </p>
      <dl className="grid max-w-xl gap-3">
        {keys.map((key) => {
          const { score, comment } = given[key]
          return (
            <div key={key} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-1">
              <dt>{sheet.criteria[key].label}</dt>
              {score ? <Meter score={score} /> : <span aria-hidden />}
              {comment && (
                <dd className="col-span-2 break-words whitespace-pre-line text-muted-foreground">{comment}</dd>
              )}
            </div>
          )
        })}
      </dl>
    </div>
  )
}

/** A score of the sheet as five small segments, the number beside them for reading it exactly. */
function Meter({ score }: { score: number }) {
  return (
    <dd className="flex items-center gap-2">
      <span aria-hidden className="flex gap-0.5">
        {[1, 2, 3, 4, 5].map((i) => (
          <span key={i} className={`h-2 w-4 rounded-full ${i <= score ? "bg-primary" : "bg-border"}`} />
        ))}
      </span>
      <span className="w-8 text-right font-medium tabular-nums">
        {score}
        <span className="sr-only"> of 5</span>
      </span>
    </dd>
  )
}
