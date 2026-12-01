import { Link } from "react-router";

import { ScoreLine } from "@/components/app-shell";
import { errorMessage } from "@/lib/auth";
import {
  type ReceivedRating,
  SCORE_FIELDS,
  sheetFor,
  useReceived,
  useSubSheet,
} from "@/lib/ratings";
import { label } from "@/lib/slots";
import { formatDay } from "@/lib/time";

/**
 * Package G (CS 2), FR-15 and FR-16: what others gave the student. Performance and feedback are shown only
 * here, to the student; others see the averages of the first three scores, from 3 ratings on. A rating
 * shows once the student rated that session too, or 7 days after it.
 */
export function ReceivedRatings() {
  const received = useReceived();
  return (
    <section
      aria-labelledby="received"
      className="mt-16 grid max-w-2xl gap-4 border-t pt-10"
    >
      <h2 id="received" className="text-lg font-medium">
        Ratings you received
      </h2>
      {received.isPending && (
        <p className="text-muted-foreground">Loading your ratings…</p>
      )}
      {received.isError && (
        <p className="text-destructive">{errorMessage(received.error)}</p>
      )}
      {received.data && (
        <>
          <div className="text-sm text-muted-foreground">
            {received.data.scores ? (
              <>
                <p>What others see next to your name:</p>
                <div className="mt-1 text-foreground">
                  <ScoreLine scores={received.data.scores} />
                </div>
              </>
            ) : (
              <p>Others see your averages from 3 ratings on.</p>
            )}
            <p className="mt-2">
              Performance and feedback are only for you. A rating shows here
              once you rated that session too, or 7 days after it. Ratings are
              not anonymous: you see the session they belong to.
            </p>
          </div>
          {received.data.ratings.length > 0 ? (
            <ul className="divide-y border-y">
              {received.data.ratings.map((r) => (
                <RatingItem
                  key={`${r.session_start}-${r.submitted_at}`}
                  rating={r}
                />
              ))}
            </ul>
          ) : (
            <p className="text-sm">No ratings yet.</p>
          )}
        </>
      )}
    </section>
  );
}

function RatingItem({ rating }: { rating: ReceivedRating }) {
  return (
    <li className="grid gap-2 py-4">
      <p className="text-sm text-muted-foreground">
        {label(rating.format)}, {formatDay(rating.session_start)}
      </p>
      <RatingDetails rating={rating} />
    </li>
  );
}

/** One rating received: the four scores and the feedback, or the no-show. Also used in the overview. */
export function RatingDetails({ rating }: { rating: ReceivedRating }) {
  return (
    <>
      {rating.no_show ? (
        <p className="font-medium">
          Reported as a no-show.{" "}
          <Link
            to="/blacklist"
            className="font-normal underline underline-offset-4"
          >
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
                  {rating[f.key]} / 5
                </dd>
              </div>
            ))}
          </dl>
          <ReceivedSheet rating={rating} />
          {rating.feedback && (
            <p className="text-sm break-words whitespace-pre-line">
              {rating.feedback}
            </p>
          )}
        </>
      )}
    </>
  );
}

/**
 * FR-13: the feedback sheet of a rating received, criterion by criterion in the order of the sheet, the general
 * impression last. Comments are shown as plain text with their line breaks.
 */
function ReceivedSheet({ rating }: { rating: ReceivedRating }) {
  const sheet = useSubSheet().data;
  const given = rating.sub_feedback ?? {};
  const keys = sheet
    ? sheetFor(sheet, rating.format, rating.track).filter((key) => given[key])
    : [];
  if (!sheet || keys.length === 0) return null;
  return (
    <div className="grid gap-2 text-sm">
      <p className="text-muted-foreground">
        Feedback sheet
        {rating.track && rating.format !== "personal_fit"
          ? `, for ${label(rating.track)}`
          : ""}
        :
      </p>
      <dl className="grid gap-3">
        {keys.map((key) => {
          const { score, comment } = given[key];
          return (
            <div
              key={key}
              className="grid grid-cols-[1fr_auto] gap-x-4 gap-y-0.5"
            >
              <dt className="text-muted-foreground">
                {sheet.criteria[key].label}
              </dt>
              <dd className="font-medium tabular-nums">
                {score ? `${score} / 5` : ""}
              </dd>
              {comment && (
                <dd className="col-span-2 break-words whitespace-pre-line">
                  {comment}
                </dd>
              )}
            </div>
          );
        })}
      </dl>
    </div>
  );
}
