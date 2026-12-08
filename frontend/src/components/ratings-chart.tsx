import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"

import { formatScore, type ReceivedRating, SCORE_FIELDS } from "@/lib/ratings"
import { formatDay, formatShortDay } from "@/lib/time"

/**
 * #53: the scores received over time, one line per score; performance dashed, since only the student sees it. Its
 * own module, loaded lazily by the ratings page, so Recharts is not part of the other pages' bundle.
 */
// the performance in the colour of the app, the three public scores in lighter ones
const COLORS = {
  punctuality: "var(--chart-2)",
  engagement: "var(--chart-3)",
  preparation: "var(--chart-5)",
  performance: "var(--primary)",
} as const

export default function RatingsChart({ ratings }: { ratings: ReceivedRating[] }) {
  // oldest first, as time runs on the x axis; the index keeps two sessions on the same day apart
  const data = [...ratings].reverse().map((r, i) => ({ ...r, at: i }))
  return (
    <div className="h-72 w-full" role="img" aria-label="Your scores over time, from 1 to 5">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 8, right: 16, bottom: 0, left: -24 }}>
          <CartesianGrid stroke="var(--border)" vertical={false} />
          <XAxis
            dataKey="at"
            type="number"
            domain={[0, Math.max(data.length - 1, 1)]}
            ticks={data.map((d) => d.at)}
            tickFormatter={(i: number) => (data[i] ? formatShortDay(data[i].session_start) : "")}
            tick={{ fontSize: 12, fill: "var(--muted-foreground)" }}
            tickLine={false}
            axisLine={false}
            interval="preserveStartEnd"
          />
          <YAxis
            domain={[1, 5]}
            ticks={[1, 2, 3, 4, 5]}
            tick={{ fontSize: 12, fill: "var(--muted-foreground)" }}
            tickLine={false}
            axisLine={false}
          />
          <Tooltip
            labelFormatter={(i) => (data[Number(i)] ? formatDay(data[Number(i)].session_start) : "")}
            formatter={(value) => formatScore(Number(value))}
            contentStyle={{
              borderRadius: 12,
              border: "1px solid var(--border)",
              background: "var(--background)",
              fontSize: 13,
            }}
          />
          <Legend wrapperStyle={{ fontSize: 13 }} iconType="plainline" />
          {SCORE_FIELDS.map((f) => (
            <Line
              key={f.key}
              dataKey={f.key}
              name={f.key === "performance" ? "Performance (only you)" : f.label}
              stroke={COLORS[f.key]}
              strokeWidth={f.key === "performance" ? 2.5 : 2}
              strokeDasharray={f.key === "performance" ? "6 4" : undefined}
              dot={{ r: 3 }}
              connectNulls
              isAnimationActive={false}
            />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}
