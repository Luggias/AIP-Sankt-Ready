import { Choices } from "@/components/form"
import { languageName } from "@/lib/languages"
import { label, type SlotTopic } from "@/lib/slots"

/** #49: the two choices of `useSlotTopic`; `missing`: the form was sent without a track. */
export function SlotTopicFields({ topic, missing = false }: { topic: SlotTopic; missing?: boolean }) {
  return (
    <>
      <Choices
        legend="Track"
        hint={topic.tracks.length > 1 ? "What this session prepares for, one of the tracks in your profile." : undefined}
        multiple={false}
        options={topic.tracks.map((t) => ({ value: t, label: label(t) }))}
        value={topic.track ? [topic.track] : []}
        onChange={([t]) => topic.setTrack(t)}
        error={missing && !topic.track ? "Choose the track this slot is for." : undefined}
      />
      <Choices
        legend="Languages"
        hint="At least one. Others find this slot when they search for one of them."
        keepOne
        options={topic.all.map((l) => ({ value: l, label: languageName(l) }))}
        value={topic.languages}
        onChange={(next) => next.length > 0 && topic.setLanguages(next)}
      />
    </>
  )
}
