import { $createLinkNode, $isAutoLinkNode, AutoLinkNode, LinkNode } from '@lexical/link'
import { $getSelection, $isRangeSelection, $isTextNode, $nodesOfType } from 'lexical'
import { safeLink } from './nodes'

// Keep authored labels and every meaningful path, query and fragment.
export function urlLabelRange(text: string, href: string) {
  const scheme = text.match(/^https?:\/\//i)
  if (!scheme || safeLink(text) !== href) return null
  return { start: scheme[0].length, end: /^https?:\/\/[^/?#]+\/$/i.test(text) ? text.length - 1 : text.length }
}

export function $compactEditorLinks(includeCaret: boolean) {
  for (const link of [...$nodesOfType(AutoLinkNode), ...$nodesOfType(LinkNode)]) {
    // An automatic URL can still grow character by character while it is being typed.
    if (!includeCaret && $isAutoLinkNode(link)) {
      const following = link.getNextSibling()?.getTextContent() ?? ''
      const selection = $getSelection()
      const inOtherBlock = $isRangeSelection(selection) &&
        !selection.anchor.getNode().getTopLevelElement()?.is(link.getTopLevelElement())
      if (!/^[.,!?;:)}\]]*\s/.test(following) && !inOtherBlock) continue
    }
    if (!link.isAttached() || ($isAutoLinkNode(link) && link.getIsUnlinked())) continue
    const parts = link.getChildren()
    const href = safeLink(link.getURL())
    if (!href || !parts.every($isTextNode)) continue
    const text = link.getTextContent()
    const range = urlLabelRange(text, href)
    if (!range) continue
    // A regular link has an independent label; the automatic matcher would
    // otherwise discard the destination when its protocol leaves the text.
    if ($isAutoLinkNode(link)) {
      link.replace($createLinkNode(href, {
        target: link.getTarget(), rel: link.getRel(), title: link.getTitle(),
      }), true)
    }
    let offset = 0
    for (const part of parts) {
      const start = offset
      offset += part.getTextContentSize()
      const label = text.slice(Math.max(start, range.start), Math.min(offset, range.end))
      if (label) {
        part.setTextContent(label)
        const selection = $getSelection()
        if ($isRangeSelection(selection)) {
          for (const point of [selection.anchor, selection.focus]) {
            if (point.key === part.getKey()) {
              const prefix = Math.max(0, range.start - start)
              point.set(part.getKey(), Math.max(0, Math.min(label.length, point.offset - prefix)), 'text')
            }
          }
        }
      } else part.remove()
    }
  }
}
