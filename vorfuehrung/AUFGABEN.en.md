# Tasks

Finished tasks since the last review: **3**

The lead looks after this file. The most urgent things are at the top.

**Still applies, for everyone:** At most two open cards per role.

**Rules for everyone:**

- Never two people in the same scene.
- Start the harbour once before every commit.

## Questions for the user

| No. | Question | Answers | Recommendation | Found in |
| --- | --- | --- | --- | --- |
| F1 | Should the harbour stay open in a storm? | | Yes, but the cranes stand still | docs/hafen/WETTER.md |
| F2 | Can the old seagulls leave the game? | Yes, delete them / No, keep them | Yes, the new ones land on the masts too | docs/grafik/MOEWEN.md |

### Decisions

- Ships only honk at noon.
- The lighthouse stays red and white. That way you can spot it on the small map too.

## In progress

| No. | Task | Who | Done when … | Needs |
| --- | --- | --- | --- | --- |
| 12 | The crane holds the crate even above water, reopened (1) | Coder | 50 crates are loaded without losing one | |
| 13 | Lighthouse for the harbour entrance | Graphics | it stands in the game by day and by night | |
| 14 | Conveyor belt from the quay to the hall | Level design | a crate arrives without a jam | 12 |
| 15 | No more stutters at night | Performance | 60 frames per second with 200 lanterns | |
| 16 | Save and load with moving cranes | Tester | everything is back in its place after loading | |

**13:** The user wants a warm light. One turn takes eight seconds.

## Up next

| No. | Task | Who | Done when … | Needs |
| --- | --- | --- | --- | --- |
| 17 | Fog above the water | Graphics | you can still make out the entrance | 13 |
| 18 | Warehouse shows what is missing | Level design | you see it without a click | |

### On 17: Fog above the water

Thick in the morning, gone by noon. A clear strip stays open in front of the lighthouse.

## Done since the last review

| No. | Task | Who | Done when … |
| --- | --- | --- | --- |
| 8 | Ships dock at the right quay | Coder | ten ships in a row dock correctly |
| 9 | Containers in four colours | Graphics | every kind of goods has its colour |
| 10 | Harbour loads in under five seconds | Performance | measured three times |

## Ideas of the user

- **A train to the hinterland:** It picks up the containers at the quay and stops at three stations.

It may well look old, with steam and a bell.

- **Snow in winter:** It stays on the containers until somebody moves them.
