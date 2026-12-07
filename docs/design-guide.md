# Theme and visual design guide

Run `npm run dev:preview` to open the normal Feed route with deterministic fixture data. The command enables the fixture session only in development, makes no API or database requests, and keeps preview interactions in memory. Use the ordinary app development setup for API integration work.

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

1. Run `npm run dev:preview` and open the Feed route shown by Vite.
2. Change shared tokens in `src/index.css` or the relevant pattern styles in `src/pages/timeline.css`.
3. Check feed, reply preview, discussion, and composer together at desktop and phone widths.
4. Keep fixture scenarios deterministic. If a presentation pattern needs data, supply it through the same input used by the app rather than adding API calls to preview mode.

Preview is the normal Feed presentation with a fixture session and selectable fixture data, not a separate product page.
