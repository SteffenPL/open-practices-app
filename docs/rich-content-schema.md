# Rich content schema

## What authors can use

Practices and comments use the same editor. Open the local signed-in composer with `npm run dev:editor`.

| Control | What it does |
| --- | --- |
| Formatting toolbar | Apply bold, italic, underline, strikethrough, or inline code. Use H1, H2, and H3 for headings. |
| Block controls | Insert a numbered or bulleted list, blockquote, code block, or horizontal divider. |
| Links | Type or paste an HTTP(S) URL in a sentence to make it clickable. Both the composer and published post show compact URL labels. Pasted links shorten immediately. Typed links shorten when you finish with a space, start another paragraph, or leave the editor. To give a link a label, select the label and use the chain icon. |
| Link gallery | External links appear below the text, once per destination. With four or more links, use the arrows to cycle through the gallery. Remove a banner while composing or editing to keep just its inline link. |
| ＋ | Choose a PNG, JPEG, GIF, or WebP image up to 3 MB (3,000,000 bytes) per image. You can also paste an image. |
| Formatting toggle | Show or hide the formatting toolbar while writing. |
| Emoji | Insert an emoji at the cursor. |
| @ | Search public profiles by display name or verified GitHub login. A mention links to the profile and keeps the display name used when writing. |

## Stored document

The API validates a version 1 Lexical snapshot before saving it. Its `root.children` can contain paragraphs, H1–H3 headings, lists with list items, quotes, code blocks, horizontal rules, and image nodes. Inline content includes formatted text, links, automatic links, tabs, and line breaks. Both practices and comments use this format for publishing and editing.

External links store their destination in `url`. A profile mention is a link with a local `/#/profile/<UUID>` destination. Images store `src`, `altText`, and an optional `title`. Earlier posts can contain absolute HTTP(S) image sources. Upload and paste embed raster data in the snapshot.

A single root-level `url-gallery` node can store `removedUrls`. Dismissing a card preserves the source URL for search, export, and agent context. Older `url-preview` nodes carry their own destination, optional title, and collapsed state.

Gallery cards display direct images and preview images declared by public HTTPS pages through Open Graph or Twitter Card metadata. GitHub repository cards can also use the GitHub API title. A missing or unavailable image leaves the text card usable.

The planned artifact citation extends person mentions with Skill and Bundle autocomplete and pasted short-address resolution. The saved destination is the artifact permalink. See [spec #41](https://github.com/SteffenPL/open-practices-app/issues/41).
