import { Link } from "react-router"

import { formatScore, type ReceivedRating, SCORE_FIELDS, sheetFor, useSubSheet } from "@/lib/ratings"
import { label } from "@/lib/slots"
import { formatDay } from "@/lib/time"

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

function RatingItem({ rating }: { rating: ReceivedRating }) {
  return (
    <li className="grid gap-2 py-4">
      <p className="text-sm text-muted-foreground">
        {label(rating.format)}, {formatDay(rating.session_start)}
      </p>
      <RatingDetails rating={rating} />
    </li>
  )
}

/** One rating received: the four scores and the feedback, or the no-show. Also used in the overview. */
export function RatingDetails({ rating }: { rating: ReceivedRating }) {
  return (
    <>
      {rating.no_show ? (
        <p className="font-medium">
          Reported as a no-show.{" "}
          <Link to="/blacklist" className="font-normal underline underline-offset-4">
            See whether it counts
          </Link>
        </p>
      ) : (
        <>
          <dl className="grid grid-cols-2 gap-x-6 gap-y-1 text-sm sm:grid-cols-4">
            {SCORE_FIELDS.map((f) => (
              <div key={f.key}>
                <dt className="text-muted-foreground">{f.label}</dt>
                <dd className="font-medium tabular-nums">
                  {f.key === "performance" && rating.performance !== null
                    ? formatScore(rating.performance) // #53: one decimal, the mean of the sheet
                    : rating[f.key]}{" "}
                  / 5
                </dd>
              </div>
            ))}
          </dl>
          <ReceivedSheet rating={rating} />
          {rating.feedback && <p className="text-sm break-words whitespace-pre-line">{rating.feedback}</p>}
        </>
      )}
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
      <dl className="grid gap-3">
        {keys.map((key) => {
          const { score, comment } = given[key]
          return (
            <div key={key} className="grid grid-cols-[1fr_auto] gap-x-4 gap-y-0.5">
              <dt className="text-muted-foreground">{sheet.criteria[key].label}</dt>
              {score ? <dd className="font-medium tabular-nums">{score} / 5</dd> : <span aria-hidden />}
              {comment && <dd className="col-span-2 break-words whitespace-pre-line">{comment}</dd>}
            </div>
          )
        })}
      </dl>
    </div>
  )
}
