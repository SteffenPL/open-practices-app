import { useCallback, useEffect, useState } from 'react'
import { AutoLinkPlugin, createLinkMatcherWithRegExp, type LinkMatcher } from '@lexical/react/LexicalAutoLinkPlugin'
import { ClickableLinkPlugin } from '@lexical/react/LexicalClickableLinkPlugin'
import { useLexicalComposerContext } from '@lexical/react/LexicalComposerContext'
import { $isCodeNode } from '@lexical/code'
import { $getRoot, $hasUpdateTag, $isParagraphNode, BLUR_COMMAND, COMMAND_PRIORITY_LOW, PASTE_TAG, RootNode } from 'lexical'
import { $createUrlGalleryNode, safeLink, UrlGalleryNode } from './nodes'
import { LinkGallery } from './LinkGallery'
import { collectLinkGalleryItems } from './link-gallery-data'

import { $compactEditorLinks } from './compactLinks'

function trimUrlPunctuation(value: string) {
  let url = value.replace(/[.,!?;:]+$/, '')
  for (const [open, close] of [['(', ')'], ['[', ']'], ['{', '}']]) {
    while (url.endsWith(close) && (url.split(close).length - 1) > (url.split(open).length - 1)) url = url.slice(0, -1)
  }
  return url
}

const matchWebUrl = createLinkMatcherWithRegExp(/https?:\/\/[^\s<>]+/i)
const excludedParents = [$isCodeNode]

const urlMatcher: LinkMatcher = text => {
  const match = matchWebUrl(text)
  if (!match) return null
  const cleanText = trimUrlPunctuation(match.text)
  const url = safeLink(cleanText)
  return url ? { ...match, text: cleanText, length: cleanText.length, url } : null
}
const URL_MATCHERS: LinkMatcher[] = [urlMatcher]

export function EditorLinksPlugin() {
  const [editor] = useLexicalComposerContext()
  const [items, setItems] = useState<ReturnType<typeof collectLinkGalleryItems>>([])
  useEffect(() => {
    const refresh = (editorState = editor.getEditorState()) => {
      const next = collectLinkGalleryItems(editorState.toJSON())
      setItems(current => current.length === next.length &&
        current.every((item, i) => item.url === next[i].url && item.title === next[i].title) ? current : next)
    }
    refresh()
    return editor.registerUpdateListener(({ editorState, dirtyElements, dirtyLeaves }) => {
      if (dirtyElements.size || dirtyLeaves.size) refresh(editorState)
    })
  }, [editor])
  useEffect(() => {
    const removeTransform = editor.registerNodeTransform(RootNode, () => {
      $compactEditorLinks($hasUpdateTag(PASTE_TAG) || !editor.getRootElement()?.contains(document.activeElement))
    })
    const removeBlur = editor.registerCommand(BLUR_COMMAND, () => {
      $compactEditorLinks(true)
      return false
    }, COMMAND_PRIORITY_LOW)
    return () => { removeTransform(); removeBlur() }
  }, [editor])
  // A hidden decorator would otherwise keep Lexical's empty-draft hint hidden.
  useEffect(() => editor.registerNodeTransform(RootNode, root => {
    const children = root.getChildren()
    const metadata = children.find(child => child instanceof UrlGalleryNode)
    if (metadata && children.every(child => child === metadata || ($isParagraphNode(child) && child.isEmpty()))) {
      metadata.remove()
    }
  }), [editor])

  const dismiss = useCallback((url: string) => {
    editor.update(() => {
      const root = $getRoot()
      let metadata = root.getChildren().find((child): child is UrlGalleryNode => child instanceof UrlGalleryNode)
      if (!metadata) { metadata = $createUrlGalleryNode(); root.append(metadata) }
      metadata.setRemovedUrls([...metadata.getRemovedUrls(), url])
    })
  }, [editor])
  return <>
    <AutoLinkPlugin matchers={URL_MATCHERS} excludeParents={excludedParents} />
    <ClickableLinkPlugin />
    {items.length > 0 && <section className="editor-link-gallery" aria-label="Link gallery"><LinkGallery items={items} onRemove={dismiss} /></section>}
  </>
}
