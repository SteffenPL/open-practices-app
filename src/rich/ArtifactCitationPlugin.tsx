import { useEffect } from 'react'
import { $isLinkNode } from '@lexical/link'
import { $getRoot, $isTextNode } from 'lexical'
import { useLexicalComposerContext } from '@lexical/react/LexicalComposerContext'
import { ARTIFACT_CITATION_TITLE, artifactCitationId, fetchArtifactCitationLabels, isGeneratedArtifactLabel } from './artifactCitationLabels'
import { useAppDataSource } from '../data/app-data-source'

/** Refresh only generated short-address labels while leaving authored link text intact. */
export function ArtifactCitationPlugin() {
  const dataSource = useAppDataSource()
  const [editor] = useLexicalComposerContext()
  useEffect(() => {
    let active = true
    let lastSignature = ''
    return editor.registerUpdateListener(({ editorState }) => {
      const citations = editorState.read(() => {
        const found = new Map<string, string>()
        for (const text of $getRoot().getAllTextNodes()) {
          const parent = text.getParent()
          if (!$isLinkNode(parent)) continue
          const id = artifactCitationId(parent.getURL())
          const label = parent.getTextContent()
          if (id && parent.getTitle() === ARTIFACT_CITATION_TITLE && isGeneratedArtifactLabel(label)) found.set(id, label)
        }
        return found
      })
      const signature = [...citations].sort(([a], [b]) => a.localeCompare(b)).map(([id, label]) => `${id}:${label}`).join('|')
      if (!signature || signature === lastSignature) return
      lastSignature = signature
      void fetchArtifactCitationLabels([...citations.keys()], dataSource.request).then(labels => {
        if (!active) return
        editor.update(() => {
          for (const text of $getRoot().getAllTextNodes()) {
            const parent = text.getParent()
            if (!$isLinkNode(parent) || parent.getTitle() !== ARTIFACT_CITATION_TITLE) continue
            const id = artifactCitationId(parent.getURL())
            const current = id ? labels.get(id) : undefined
            const original = id ? citations.get(id) : undefined
            if (!current || !original || parent.getTextContent() !== original || current === original) continue
            const children = parent.getChildren()
            const firstText = children.find($isTextNode)
            if (!$isTextNode(firstText)) continue
            firstText.setTextContent(current)
            for (const child of children) {
              if (child !== firstText) child.remove()
            }
          }
        })
      }).catch(() => {})
    })
  }, [editor, dataSource])
  return null
}
