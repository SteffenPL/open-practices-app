# Rich content schema

## What authors can use

| In the editor | Available elements |
| --- | --- |
| Format menu | Paragraph, Heading 1, Heading 2, Heading 3. A Practice can start with any of these. |
| Keyboard | Bold, italic, and underline with Ctrl+B/I/U on Windows or Linux, or Cmd+B/I/U on macOS. Enter starts a paragraph and Shift+Enter inserts a line break. |
| Links | Select text and choose **Add link**, or paste a URL into an empty paragraph to create an editable preview. |
| Images | Enter an image URL, upload a raster image, or paste one from the clipboard. |

The published view also renders strikethrough and inline code when present in the document. They have no dedicated toolbar controls. Lists, blockquotes, and fenced code blocks are outside the current publishing schema.

## Stored document

Practices and replies share the same version 1 Lexical document schema. The root is a `root` node with an array of supported block nodes. Supported blocks are `paragraph`, `heading` (`h1` through `h3`), `url-preview`, and `linebreak`; supported inline nodes are `text` and `link`; `image` is a block decorator node.

Text nodes preserve Lexical's formatting bitmask, detail, mode, and style. Links preserve editable child text and accept only absolute `http` or `https` destinations. URL preview nodes store `url`, optional `title`, and the author's `collapsed` choice. Images store `src`, `altText`, and optional `title`; sources are absolute HTTP(S) URLs or base64 embedded PNG, JPEG, GIF, or WebP data up to 300 KB. The client embeds pasted and uploaded raster files up to 300 KB. Image-only documents are valid.

The API validates and reconstructs this allowlisted structure before persistence. It rejects unsupported node types, unsafe link schemes, oversized/deep trees, malformed text and unsupported headings. Readers render the same schema as React nodes and ignore unknown nodes, so malformed historical data cannot crash a feed. Plain URL paragraphs show a preview card only when metadata is available; otherwise they remain clickable plain links. A sole inline link whose label looks like a URL uses its stored `link.url` destination. Authors can insert a URL preview and persist a title, destination, and collapsed choice; an authored title takes precedence over fetched metadata. The URL remains clickable in either state, and preview failure never affects publishing.

Metadata is best-effort. The server fetches only repository metadata from the fixed GitHub API for HTTPS `github.com/{owner}/{repo}` URLs. Requests have a two-second timeout, a 32 KB response limit, no redirect following, and a ten-minute in-memory cache. Other hosts and unsupported GitHub URLs use the ordinary hostname and link. No arbitrary URL is fetched server-side. This metadata endpoint is optional; offline, rate-limited, private, deleted, or otherwise unavailable repositories remain valid links. Reader-side preview state is local; the author's collapsed choice is persisted in the document.

Search, context, and export consumers should treat this versioned Lexical document as the source body and recursively recognize `text`, `link`, and `image` nodes. Link destinations live in `link.url`; embedded image bytes or remote references live in `image.src`. Do not infer arbitrary server-side preview fetches from stored URLs.
