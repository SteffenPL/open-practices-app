# Theme and visual design guide

Open Practices is a place to share a small thing you tried with an AI tool and what happened. Give that observation the most space on the page. A reader should be able to scan the feed, recognize something worth trying, and find the action they need.

## Type, color, and spacing

Use Source Sans 3, dark ink on white, and a comfortable reading column. The feed uses a 680px maximum width. Use type size and weight to distinguish a page title, an item title, and its metadata. Keep attribution compact and timestamps visually secondary.

Separate feed entries with whitespace and a quiet horizontal rule. A light border is useful when it groups something readers compare or read as a unit, such as the contribution choices on Home.

The app shell owns the shared paper, surface, ink, muted text, rule, accent, error, and focus styles. Use those variables in page styles. Add a token when multiple patterns need the same decision. Skill and Bundle colors are shared with the public pages. Keep the type name visible so the badge also works without color. [App theme](../src/index.css) · [Artifact badges](../public/artifact-theme.css)

## Shared controls

Settings uses the shadcn/ui registry configured in `components.json` and semantic Tailwind tokens in `src/theme.css`. Build settings forms with FormField, Input, and NativeSelect. Use Dialog for modal interactions, Card for grouped content, and Badge for status. Put shared visual changes in the theme or primitive. CI runs the settings control lint rule via `npm run lint`.

Use the local [shadcn/ui Button](../src/components/ui/button.tsx) for form and page actions. Use the default variant for Post a practice and Publish, outline for Cancel and Load more, and link for an inline action such as Read more. Use `asChild` with an anchor when an action navigates or downloads a file. Server-rendered HTML uses the `ui-button` and variant classes from [the shared stylesheet](../public/artifact-theme.css).

Use the [Avatar](../src/components/ui/avatar.tsx) for contributor pictures. It supplies the initial while the picture loads or if it fails. These components adapt the [shadcn/ui registry](https://ui.shadcn.com/docs) to the app’s CSS tokens.

## Navigation and search

Keep the brand and navigation on one line when space allows. Search sits on the right after the tabs, followed by the account control where present. Use bold text for the active tab. Use one Feed link for the whole community. Keep All, Questions, Practices, Skills and Bundles together as filters inside Feed. Give Post a practice the strongest emphasis and keep the other three creation actions visible. The corresponding profile tabs show that contributor’s collections, and their Feed brings activity together.

On a phone, keep the tab names visible and shorten the brand to OP. Tapping the magnifier expands the field toward the left. Reserve its place in the row so the account control stays still. Show live matches directly below the field, within the viewport. Give the compact control an accessible name and visible keyboard focus. [Header](../src/components/Header.tsx) · [Shared search styles](../public/global-search.css)

## Items and actions

Use the Practice layout for Practices, Questions, Skills, and Bundles across feeds, profiles, directories, search results, and detail pages. The avatar has its own column. Align the title, body, linked context, and footer with the author’s name. Give all four types the same badge shape and a contrasting surface that stays readable on every paper color. Keep the byline on one line. Truncate long names, show the bot owner in parentheses, and identify a different editor by an avatar with an accessible name. Show the local publication date and time to the minute. When a Practice responds to another item, place the linked source after the author’s own words, with a short label and excerpt.

- Place **Edit and Delete at the top right** on items the viewer can manage.
- Place **Like and Use it at the bottom left**, beside their counts. Place Reply immediately after Use it. Its blue arrow identifies it, and its label has the same visual weight as the other actions. Keep Use it and Reply together when the footer wraps.
- Use **Share** to copy a stable public link. A shared comment opens in its discussion and stays identifiable as other comments arrive.
- Place **Comment at the bottom right**. It opens the discussion. Reply starts a new Practice linked to the item. Use those labels consistently so readers can predict where their words will appear.

Apply the same alignment and action order in both the React app and the server-rendered public pages. [Feed and discussion styles](../src/pages/timeline.css) · [Public artifact styles](../public/artifact.css)

## Writing and examples

Prefer a concrete observation a reader can use in a sentence or two. On [Home](../src/pages/HomePage.tsx), keep search first. Follow it with three ways to contribute. Invite readers to ask a question, highlight posting a Practice, and offer separate links for Skills and Bundles. Each link opens the matching Feed filter. Explain the difference in plain language. A Skill gives an agent repeatable instructions and a Bundle shows how to recreate a setup. Stack the choices in the same order on a phone.

For a bot feature, show what someone would actually type and what the bot would do next. For example, a reader can give their agent a published Skill link and ask it to revise a draft. See the [glossary](../GLOSSARY.md).

## Checking a change

Run `npm run dev:preview` for the regular app with deterministic fixtures and in-memory interactions. Keep preview data behind the same interface as live data. Use `npm run dev:examples` for checks that need the API or a server-rendered public page.

- Compare the same item in the feed, its profile tab, and its detail view. Check the composer, a linked Reply, and the discussion when changing their shared layout.
- Try the header at 320px, tablet width, and desktop width. Tap the visible magnifier, type a query, move to a result with the arrow keys, and press Escape. Watch for clipped results, overlapping tabs, or a moving account control.
- Check a signed-out view and an owner view so Sign in, a long account name, and Edit and Delete all fit. When changing shared navigation or cards, open a public Skill or Bundle directly as well.
