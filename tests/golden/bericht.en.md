# Numbers for the examiner: 28 Dec 2026, 12:00 to 28 Dec 2026, 14:00 (2 h)

- **Project:** E:\Beispiel\Mein Spiel
- **Transcripts:** 3 with 71 lines from the period

> Small period: calls: 23, fewer than 100. A single incident shifts every rate per 100 calls a lot.

## All numbers

| Number | Value | per 100 calls | How it was counted |
| --- | --- | --- | --- |
| Messages | 2 | 8.7 | Each message to a session or a helper once, when it was sent. Failed ones don't count. |
| Messages with “Platz”, “Slot” | 1 | 4.3 | The text contains at least one of them, even as part of a word. Upper and lower case are the same. |
| Commits | 5 | 21.7 | By author date, without merges. Each one counts once: on the main branch, otherwise on the first branch that has it. |
| Files changed in two open branches | 1 | – | As of the end of the period, each branch compared with the main branch. Uncommitted changes don't count. |
| Tool calls | 23 | – | Each call once, when it began, including those of helpers. |
| Failed calls | 4 | 17.4 | Results with an error. What the user stopped doesn't count. |
| Longest run of failed calls | 4 | – | How many calls of the same session failed one after another, with no success in between. |
| Repetitions | 1 | 4.3 | Runs in which the same call with the same input came at least three times in a row. A run counts once. |
| Context summaries | 1 | 4.3 | How often the context of a session was summarised, without helpers. |
| Context summaries in the middle of a task | 1 | 4.3 | Those of them where at least two different tools appear both in the 10 calls before and in the 5 after. |
| Time spent waiting for the user | 0 s | 0 s | Time from a question to its answer. Approvals in the terminal are not in the transcript and are missing here. |
| Questions without an answer | 1 | – | Still open at the end of the period, including those of a session that has ended since. |
| Waiting time of the open questions | 10 min | – | From the question to the end of the period, not included in the waiting time above. |
| Corrected by the user | 1 | 4.3 | Messages from the user while the session was still working. |
| Stopped by the user | 1 | 4.3 | Interrupted with Esc or a call rejected. Both at once count once. |
| Usage, weighted | 59,850 | 260,217 | Tokens of all responses including helpers, weighted by the price list. 1 is one input token of Opus 5.6. |
| Of that, read again after context summaries | 1,350 | 5,870 | Input and cache writes of the first response after each context summary, weighted. |
| Share of usage spent on reading again | 2.3% | – | The line above divided by the weighted usage. |
| Model responses | 21 | 91.3 | Each response once, even if it appears in several lines or transcripts. |
| Input tokens | 2,100 | 9,130 | Not weighted, without cache. |
| Tokens written to the cache | 21,000 | 91,304 | Not weighted, for 5 minutes and for 1 hour together. |
| Tokens read from the cache | 210,000 | 913,043 | Not weighted. |
| Output tokens | 4,200 | 18,261 | Not weighted. |
| Running time of Godot | 25 min | 1 h 49 min | How long Godot ran for a session. Measured only while the office was running. |
| Running time of Blender | 0 s | 0 s | How long Blender ran for a session. Measured only while the office was running. |
| The office was running | 1 h 0 min | – | How much of the period the office measured. |

## By session

Sessions with the same name share a line.

| Number | Grafik | Spiel |
| --- | --- | --- |
| Tool calls | 6 | 17 |
| Failed calls | 4 | 0 |
| Longest run of failed calls | 4 | 0 |
| Repetitions | 1 | 0 |
| Context summaries | 0 | 1 |
| Context summaries in the middle of a task | 0 | 1 |
| Questions without an answer | 1 | 0 |
| Waiting time of the open questions | 10 min | 0 s |
| Corrected by the user | 1 | 0 |
| Stopped by the user | 1 | 0 |
| Usage, weighted | 14,250 | 45,600 |
| Of that, read again after context summaries | 0 | 1,350 |
| Model responses | 5 | 16 |
| Input tokens | 500 | 1,600 |
| Tokens written to the cache | 5,000 | 16,000 |
| Tokens read from the cache | 50,000 | 160,000 |
| Output tokens | 1,000 | 3,200 |
| Running time of Godot | 0 s | 25 min |

## Messages

| Pair | Count |
| --- | --- |
| Grafik → Spiel | 1 |
| Spiel → Grafik | 1 |

## Messages with “Platz”, “Slot”

| Word | Count |
| --- | --- |
| Platz | 1 |
| Slot | 1 |

## Commits

| Branch | Count |
| --- | --- |
| tor | 3 |
| main | 2 |

## Files changed in two open branches

| File (branches) | Count |
| --- | --- |
| spiel/welt.gd (licht, tor) | 2 |

## Error texts

An error is the same if its text is the same apart from numbers.

| Text | Count |
| --- | --- |
| Zeile #: Farbe \| fehlt | 3 |
| Sperre belegt | 1 |
