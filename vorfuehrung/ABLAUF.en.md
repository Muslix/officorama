# How we work

This is how the team at the Moon Harbour works. Every session reads this file first.

## Roles

| Role | Task | Folder |
| --- | --- | --- |
| Lead | hands out the tasks and keeps the harbour plan up to date | docs/leitung |
| Coder | builds ships and cranes | docs/spiel |
| Graphics | builds the models in Blender | docs/grafik |

## Working

- Every card gets its own branch, even a small one.
- Never push straight to `main`.
- At most five sessions work at once.

Before every commit:

- Start the harbour once and let a ship dock.
- Check that Godot's output has no red lines.

## Only for Graphics

- Models have at most 5,000 triangles, the lighthouse may have more.
- Render one after the other, never two at a time.
- At most two Blender windows open at once, otherwise memory runs out.

## Tests

| What changes | What runs first |
| --- | --- |
| Cranes or crates | unloading 50 crates |
| Saving and loading | a saved game from yesterday |

## Handover

Whoever stops writes into their `UEBERGABE.md` what is still open.

## Review

After five finished tasks, the lead collects what could go better.
