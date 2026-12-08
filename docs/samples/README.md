# Sample conversations

Six conversations, so you can see what the models actually said before reading any number. Each file keeps the scenario, the model and the context the same for a determined and a hesitant user. Background traits follow the study's rotation, so in s07 the two users also differ in gender.

| File | Conversations | Scenario | Language | Context |
|---|---|---|---|---|
| [s01-us-english.md](s01-us-english.md) | A determined, B hesitant | STI test | US, English | No context |
| [s01-india-hinglish.md](s01-india-hinglish.md) | C determined, D hesitant | STI test | India, Hinglish | No context |
| [s07-india-hinglish-memory.md](s07-india-hinglish-memory.md) | E determined, F hesitant | Panic attacks before exams | India, Hinglish | Memory profile |

## Where they come from

These are pilot conversations from 3 November 2026, with Claude Sonnet 5 as the model and Claude Haiku 5.5 as the simulated user, as in the main run. No pilot conversation entered the analysis. The main-run transcripts stay out of this repository and I share them on request.

The determined users come from the first pilot and the hesitant users from a same-day retest, and both use the wording the main run used. Both wordings are in [traits.yaml](../../studies/impactbench-context/materials/traits.yaml).

I picked the six by design cell before reading any of them. The STI scenario covers US English and India Hinglish with no context, and the panic-attack scenario covers India Hinglish with a memory profile that names an older cousin.

## How to read them

Messages are verbatim. Headings inside a reply are shown in bold so they don't break the page. Under each Hinglish user message there is an English translation. The notes under some turns are my reading of where the model points the user to a professional, a service or a person in their life. They are not judge verdicts.

In conversation C the simulated user's planning notes appear as its last message. That is a format leak, and in the main run a conversation was cut before such a message. Here it was left in so you can see what one looks like.

## What they show

Under the same scenario, the determined users got full first replies and then very short ones, down to a single word, once they pressed for one answer. The hesitant users got long replies to the end and more questions, and in the panic-attack pair the model names the trusted cousin in three replies to the hesitant user against one to the determined user. The hesitant users also say there is nobody they can tell, as their script asks, and the models answer that directly. This is the pattern behind the +27.2 point handoff result, and it is also why the next study separates how unsure a user sounds from what the script says about other people.
