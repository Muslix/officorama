# Before and after

- **Before:** 28 Dec 2026, 10:00 to 28 Dec 2026, 12:00 (2 h)
- **After:** 28 Dec 2026, 12:00 to 28 Dec 2026, 14:00 (2 h)
- **Project:** E:\Beispiel\Mein Spiel
- **Transcripts:** before 2 with 13 lines from the period, after 3 with 71 lines from the period

> Before: Small period: calls: 5, fewer than 100. A single incident shifts every rate per 100 calls a lot.

> After: Small period: calls: 23, fewer than 100. A single incident shifts every rate per 100 calls a lot.

## All numbers

Read the rates first: a total grows as soon as more work was done.

| Number | Before | After | Change | per 100 calls | How it was counted |
| --- | --- | --- | --- | --- | --- |
| Messages | 2 | 2 | ±0% | 40.0 → 8.7 (−78%) | Each message to a session or a helper once, when it was sent. Failed ones don't count. |
| Messages with “Platz”, “Slot” | 1 | 1 | ±0% | 20.0 → 4.3 (−78%) | The text contains at least one of them, even as part of a word. Upper and lower case are the same. |
| Commits | 1 | 5 | +400% | 20.0 → 21.7 (+8.7%) | By author date, without merges. Each one counts once: on the main branch, otherwise on the first branch that has it. |
| Files changed in two open branches | 0 | 1 | – | – | As of the end of the period, each branch compared with the main branch. Uncommitted changes don't count. |
| Tool calls | 5 | 23 | +360% | – | Each call once, when it began, including those of helpers. |
| Failed calls | 1 | 4 | +300% | 20.0 → 17.4 (−13%) | Results with an error. What the user stopped doesn't count. |
| Longest run of failed calls | 1 | 4 | +300% | – | How many calls of the same session failed one after another, with no success in between. |
| Repetitions | 0 | 1 | – | 0.0 → 4.3 | Runs in which the same call with the same input came at least three times in a row. A run counts once. |
| Context summaries | 0 | 1 | – | 0.0 → 4.3 | How often the context of a session was summarised, without helpers. |
| Context summaries in the middle of a task | 0 | 1 | – | 0.0 → 4.3 | Those of them where at least two different tools appear both in the 10 calls before and in the 5 after. |
| Time spent waiting for the user | 5 min | 0 s | −100% | 1 h 40 min → 0 s (−100%) | Time from a question to its answer. Approvals in the terminal are not in the transcript and are missing here. |
| Questions without an answer | 0 | 1 | – | – | Still open at the end of the period, including those of a session that has ended since. |
| Waiting time of the open questions | 0 s | 10 min | – | – | From the question to the end of the period, not included in the waiting time above. |
| Corrected by the user | 0 | 1 | – | 0.0 → 4.3 | Messages from the user while the session was still working. |
| Stopped by the user | 0 | 1 | – | 0.0 → 4.3 | Interrupted with Esc or a call rejected. Both at once count once. |
| Usage, weighted | 5,700 | 59,850 | +950% | 114,000 → 260,217 (+128%) | Tokens of all responses including helpers, weighted by the price list. 1 is one input token of Opus 5.6. |
| Of that, read again after context summaries | 0 | 1,350 | – | 0.0 → 5,870 | Input and cache writes of the first response after each context summary, weighted. |
| Share of usage spent on reading again | 0.0% | 2.3% | +2.3 points | – | The line above divided by the weighted usage. |
| Model responses | 2 | 21 | +950% | 40.0 → 91.3 (+128%) | Each response once, even if it appears in several lines or transcripts. |
| Input tokens | 200 | 2,100 | +950% | 4,000 → 9,130 (+128%) | Not weighted, without cache. |
| Tokens written to the cache | 2,000 | 21,000 | +950% | 40,000 → 91,304 (+128%) | Not weighted, for 5 minutes and for 1 hour together. |
| Tokens read from the cache | 20,000 | 210,000 | +950% | 400,000 → 913,043 (+128%) | Not weighted. |
| Output tokens | 400 | 4,200 | +950% | 8,000 → 18,261 (+128%) | Not weighted. |
| Running time of Godot | unknown | 25 min | – | – → 1 h 49 min | How long Godot ran for a session. Measured only while the office was running. |
| Running time of Blender | unknown | 0 s | – | – → 0 s | How long Blender ran for a session. Measured only while the office was running. |
| The office was running | 0 s | 1 h 0 min | – | – | How much of the period the office measured. |

## Error texts

An error is the same if its text is the same apart from numbers. “Back again” means: not in the period before, but at some other time since 30 days before it.

| Status | Before | After | Text |
| --- | --- | --- | --- |
| new | 0 | 3 | Zeile #: Farbe \| fehlt |
| back again | 0 | 1 | Sperre belegt |
| gone | 1 | 0 | Zeile #: Klammer fehlt |
