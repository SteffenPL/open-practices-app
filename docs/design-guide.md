# Theme and visual design guide

Use the local-only preview at `/#/__theme` while developing visual changes. It is compiled into development builds only. It supplies a local sample session and fixture data to the same `PracticeEditor`, `PracticeCard`, and discussion presentation used by the app; publish and reply actions update only in-memory preview data.

## Theme tokens

The application shell in `src/index.css` owns global tokens. Keep decisions shared across pages there: paper and surface colors, ink and muted text, rules, accent and error colors, typeface, and common control focus. Page styles should consume these variables rather than restating color values. Add tokens only when more than one pattern needs the same decision.

## Layout patterns

- Keep reading surfaces aligned to a consistent content edge and use a restrained measure for long text.
- Separate entries with whitespace and a quiet rule; avoid adding a box around every element.
- Keep attribution compact and visually secondary to the Practice body.
- A linked parent or artifact is supporting context: show it after the new Practice in a compact preview with a short label and excerpt.
- Keep actions on one clear baseline, with counts attached to their action.
- On narrow screens, collapse columns into one reading order and avoid horizontal overflow.

## Working loop

1. Open `/#/__theme` in `npm run dev`.
2. Change shared tokens in `src/index.css` or the relevant pattern styles in `src/pages/timeline.css`.
3. Check feed, reply preview, discussion, and composer together at desktop and phone widths.
4. Keep presentation fixtures representative but static. If a pattern needs live data to render, introduce a presentation input shape and feed it from both the app and the preview rather than adding API calls to this route.

The preview is an iteration aid, not a second implementation. Prefer reusing the app's visual classes and patterns; keep only workshop-specific layout in `theme-preview.css`.
