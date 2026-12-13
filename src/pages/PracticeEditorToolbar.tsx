import * as PopoverPrimitive from '@radix-ui/react-popover'
import { lazy, Suspense, useCallback, useEffect, useRef, useState, type FormEvent, type MouseEvent, type ReactNode } from 'react'
import { useLexicalComposerContext } from '@lexical/react/LexicalComposerContext'
import { LinkPlugin } from '@lexical/react/LexicalLinkPlugin'
import { $createLinkNode, $isLinkNode, TOGGLE_LINK_COMMAND } from '@lexical/link'
import { $createHeadingNode, $createQuoteNode, $isHeadingNode } from '@lexical/rich-text'
import { INSERT_ORDERED_LIST_COMMAND, INSERT_UNORDERED_LIST_COMMAND, REMOVE_LIST_COMMAND, $isListNode } from '@lexical/list'
import { ListPlugin } from '@lexical/react/LexicalListPlugin'
import { $createCodeNode } from '@lexical/code'
import { $createHorizontalRuleNode } from '@lexical/react/LexicalHorizontalRuleNode'
import { $setBlocksType } from '@lexical/selection'
import {
  $createRangeSelection,
  $createParagraphNode,
  $createTextNode,
  $getRoot,
  $getNodeByKey,
  $getSelection,
  $isRangeSelection,
  $isTextNode,
  $setSelection,
  COMMAND_PRIORITY_LOW,
  COMMAND_PRIORITY_HIGH,
  FORMAT_TEXT_COMMAND,
  KEY_DOWN_COMMAND,
  PASTE_COMMAND,
  type RangeSelection,
} from 'lexical'
import {
  AtSign, Bold, Code, CodeXml, Heading1, Heading2, Heading3, Italic,
  Link2, List, ListOrdered, Minus, Plus, Quote, Smile, Strikethrough, Type, Underline,
} from 'lucide-react'
import { safeImage, safeLink, $createImageNode } from '../rich/nodes'
import { ARTIFACT_CITATION_TITLE, PENDING_ARTIFACT_CITATION_TITLE } from '../rich/artifactCitationLabels'
import { useAppDataSource } from '../data/app-data-source'

const EmojiPicker = lazy(() => import('emoji-picker-react'))

type Popover = 'link' | 'emoji' | 'mention' | null
type Profile = { id: string; display_name: string }
type ArtifactCitation = { id: string; title: string; category: 'skill' | 'bundle'; label: string; permalink: string }
type CitationTrigger = { key: string; start: number; end: number }

export function PracticeEditorToolbar({ children }: { children: ReactNode }) {
  const dataSource = useAppDataSource()
  const [editor] = useLexicalComposerContext()
  const fileRef = useRef<HTMLInputElement>(null)
  const savedSelection = useRef<RangeSelection | null>(null)
  const pendingCitationLookups = useRef(new Set<string>())
  const [toolbarVisible, setToolbarVisible] = useState(false)
  const [popover, setPopover] = useState<Popover>(null)
  const [linkValue, setLinkValue] = useState('')
  const [query, setQuery] = useState('')
  const [profiles, setProfiles] = useState<Profile[]>([])
  const [artifactQuery, setArtifactQuery] = useState('')
  const [artifactOptions, setArtifactOptions] = useState<ArtifactCitation[]>([])
  const [activeArtifactOption, setActiveArtifactOption] = useState(0)
  const artifactTrigger = useRef<CitationTrigger | null>(null)
  const [formats, setFormats] = useState<Set<string>>(new Set())
  const [blockType, setBlockType] = useState('paragraph')
  const [listType, setListType] = useState('')
  const [attachmentError, setAttachmentError] = useState('')

  useEffect(() => {
    return editor.registerUpdateListener(({ editorState }) => editorState.read(() => {
      const selection = $getSelection()
      if (!$isRangeSelection(selection)) return
      setFormats(new Set(['bold', 'italic', 'underline', 'strikethrough', 'code'].filter(format => selection.hasFormat(format as 'bold'))))
      const top = selection.anchor.getNode().getTopLevelElement()
      setBlockType(top?.getType() === 'heading' ? (top as ReturnType<typeof $createHeadingNode>).getTag() : top?.getType() || 'paragraph')
      setListType(top && $isListNode(top) ? top.getListType() : '')
    }))
  }, [editor])

  useEffect(() => editor.registerUpdateListener(({ editorState }) => editorState.read(() => {
    const selection = $getSelection()
    if (!$isRangeSelection(selection) || !selection.isCollapsed() || selection.anchor.type !== 'text') {
      artifactTrigger.current = null
      setArtifactQuery('')
      return
    }
    const node = selection.anchor.getNode()
    if (!$isTextNode(node)) return
    const before = node.getTextContent().slice(0, selection.anchor.offset)
    const match = /(?:^|\s)(@[A-Za-z0-9_-]+\/(?:skills|bundles)\/[A-Za-z0-9-]*)$/i.exec(before)
    if (!match) {
      artifactTrigger.current = null
      setArtifactQuery('')
      return
    }
    const query = match[1].slice(1)
    artifactTrigger.current = { key: node.getKey(), start: selection.anchor.offset - query.length - 1, end: selection.anchor.offset }
    setArtifactQuery(query)
    setActiveArtifactOption(0)
  })), [editor])

  useEffect(() => {
    if (!artifactQuery) { setArtifactOptions([]); return }
    let active = true
    const timer = window.setTimeout(() => {
      dataSource.request(`/api/artifact-citations?search=${encodeURIComponent(artifactQuery)}`, { headers: { Accept: 'application/json' } })
        .then(response => response.ok ? response.json() : { items: [] })
        .then(payload => { if (active) setArtifactOptions(Array.isArray(payload.items) ? payload.items : []) })
        .catch(() => { if (active) setArtifactOptions([]) })
    }, 100)
    return () => { active = false; window.clearTimeout(timer) }
  }, [artifactQuery, dataSource])

  const insertArtifactCitation = useCallback((item: ArtifactCitation) => {
    const trigger = artifactTrigger.current
    if (!trigger) return
    editor.update(() => {
      const node = $getNodeByKey(trigger.key)
      if (!$isTextNode(node)) return
      const selection = $createRangeSelection()
      selection.anchor.set(trigger.key, trigger.start, 'text')
      selection.focus.set(trigger.key, trigger.end, 'text')
      $setSelection(selection)
      const link = $createLinkNode(item.permalink, { title: ARTIFACT_CITATION_TITLE })
      link.append($createTextNode(item.label))
      const trailingSpace = $createTextNode(' ')
      selection.insertNodes([link, trailingSpace])
      trailingSpace.selectEnd()
    })
    artifactTrigger.current = null
    setArtifactQuery('')
    setArtifactOptions([])
    editor.focus()
  }, [editor])

  useEffect(() => editor.registerCommand(KEY_DOWN_COMMAND, event => {
    if (!artifactQuery || !artifactOptions.length) return false
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault()
      const direction = event.key === 'ArrowDown' ? 1 : -1
      setActiveArtifactOption(index => (index + direction + artifactOptions.length) % artifactOptions.length)
      return true
    }
    if (event.key === 'Enter' || event.key === 'Tab') {
      event.preventDefault()
      insertArtifactCitation(artifactOptions[activeArtifactOption] ?? artifactOptions[0])
      return true
    }
    if (event.key === 'Escape') {
      event.preventDefault()
      setArtifactOptions([])
      return true
    }
    return false
  }, COMMAND_PRIORITY_HIGH), [editor, artifactQuery, artifactOptions, activeArtifactOption, insertArtifactCitation])

  useEffect(() => {
    if (popover !== 'mention') return
    let active = true
    const timer = window.setTimeout(() => {
      dataSource.request(`/api/profiles/search?q=${encodeURIComponent(query)}`, { headers: { Accept: 'application/json' } })
        .then(response => response.ok ? response.json() : { items: [] })
        .then(payload => { if (active) setProfiles(Array.isArray(payload.items) ? payload.items : []) })
        .catch(() => { if (active) setProfiles([]) })
    }, 120)
    return () => { active = false; window.clearTimeout(timer) }
  }, [popover, query, dataSource])

  useEffect(() => {
    if (!popover || popover === 'emoji') return
    const dismiss = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return
      setPopover(null)
      editor.update(() => { restoreSelection() })
      editor.focus()
    }
    document.addEventListener('keydown', dismiss)
    return () => document.removeEventListener('keydown', dismiss)
  }, [popover, editor])

  function rememberSelection() {
    savedSelection.current = null
    editor.getEditorState().read(() => {
      const selection = $getSelection()
      if ($isRangeSelection(selection)) savedSelection.current = selection.clone()
    })
  }

  function restoreSelection() {
    const selection = savedSelection.current
    if (selection) {
      $setSelection(selection.clone())
      return selection.clone()
    }
    const range = $createRangeSelection()
    $getRoot().selectEnd()
    const current = $getSelection()
    if ($isRangeSelection(current)) return current
    $setSelection(range)
    return range
  }

  function openPopover(next: Exclude<Popover, null>) {
    rememberSelection()
    setPopover(current => current === next ? null : next)
  }

  function formatText(format: 'bold' | 'italic' | 'underline' | 'strikethrough' | 'code') {
    editor.update(() => {
      const selection = $getSelection()
      if (!$isRangeSelection(selection)) restoreSelection()
      editor.dispatchCommand(FORMAT_TEXT_COMMAND, format as 'bold')
    })
    editor.focus()
  }

  function setBlock(type: 'h1' | 'h2' | 'h3' | 'quote' | 'code') {
    editor.update(() => {
      const selection = $getSelection()
      if (!$isRangeSelection(selection)) {
        restoreSelection()
      }
      const activeSelection = $getSelection()
      if (!$isRangeSelection(activeSelection)) return
      const top = activeSelection.anchor.getNode().getTopLevelElement()
      const shouldReset = type.startsWith('h')
        ? top != null && $isHeadingNode(top) && top.getTag() === type
        : top?.getType() === type
      $setBlocksType(activeSelection, () => {
        if (shouldReset) return $createParagraphNode()
        if (type === 'quote') return $createQuoteNode()
        if (type === 'code') return $createCodeNode()
        return $createHeadingNode(type)
      })
    })
  }

  function toggleList(kind: 'bullet' | 'number') {
    editor.update(() => {
      const selection = $getSelection()
      if (!$isRangeSelection(selection)) restoreSelection()
      const active = kind === 'bullet' ? listType === 'bullet' : listType === 'number'
      editor.dispatchCommand(active ? REMOVE_LIST_COMMAND : kind === 'bullet' ? INSERT_UNORDERED_LIST_COMMAND : INSERT_ORDERED_LIST_COMMAND, undefined)
    })
    editor.focus()
  }

  function insertEmoji(emoji: string) {
    editor.update(() => {
      const selection = restoreSelection()
      if ($isRangeSelection(selection)) selection.insertText(emoji)
    })
    setPopover(null)
    editor.focus()
  }

  function insertMention(profile: Profile) {
    editor.update(() => {
      const selection = restoreSelection()
      if (!$isRangeSelection(selection)) return
      const link = $createLinkNode(`/#/profile/${encodeURIComponent(profile.id)}`)
      link.append($createTextNode(`@${profile.display_name}`))
      const trailingSpace = $createTextNode(' ')
      selection.insertNodes([link, trailingSpace])
      trailingSpace.selectEnd()
    })
    setPopover(null)
    setQuery('')
    editor.focus()
  }

  const resolvePendingCitation = useCallback((pendingTitle: string, value: string) => {

    if (pendingCitationLookups.current.has(pendingTitle)) return
    pendingCitationLookups.current.add(pendingTitle)
    void dataSource.request(`/api/artifact-citations?url=${encodeURIComponent(value)}`, { headers: { Accept: 'application/json' } })
      .then(response => response.ok ? response.json() : { item: null })
      .then(payload => {
        const item = payload.item as ArtifactCitation | null
        pendingCitationLookups.current.delete(pendingTitle)
        editor.update(() => {
          const pending = $getRoot().getAllTextNodes()
            .map(text => text.getParent())
            .find(parent => $isLinkNode(parent) && parent.getTitle() === pendingTitle)
          if (!$isLinkNode(pending)) return
          const pendingLabelIsIntact = pending.getTextContent() === 'Resolving artifact link…'
          const destinationIsIntact = pending.getURL() === value
          if (!destinationIsIntact) { pending.setTitle(null); return }
          if (!item) {
            const children = pending.getChildren()
            const firstText = children.find($isTextNode)
            if ($isTextNode(firstText) && pendingLabelIsIntact) firstText.setTextContent(value)
            pending.setTitle(null)
            return
          }
          pending.setURL(item.permalink)
          pending.setTitle(pendingLabelIsIntact ? ARTIFACT_CITATION_TITLE : null)
          if (!pendingLabelIsIntact) return
          const children = pending.getChildren()
          const firstText = children.find($isTextNode)
          if ($isTextNode(firstText)) {
            firstText.setTextContent(item.label)
            for (const child of children) if (child !== firstText) child.remove()
          } else {
            pending.append($createTextNode(item.label))
          }
        })
      })
      .catch(() => {
        pendingCitationLookups.current.delete(pendingTitle)
        editor.update(() => {
          const pending = $getRoot().getAllTextNodes()
            .map(text => text.getParent())
            .find(parent => $isLinkNode(parent) && parent.getTitle() === pendingTitle)
          if ($isLinkNode(pending)) {
            const children = pending.getChildren()
            const firstText = children.find($isTextNode)
            if ($isTextNode(firstText) && pending.getTextContent() === 'Resolving artifact link…') firstText.setTextContent(value)
            pending.setTitle(null)
          }
        })
      })
  }, [editor, dataSource])

  useEffect(() => editor.registerUpdateListener(({ editorState }) => {
    const pending = editorState.read(() => {
      const found = new Map<string, string>()
      for (const text of $getRoot().getAllTextNodes()) {
        const link = text.getParent()
        if ($isLinkNode(link) && link.getTitle()?.startsWith(PENDING_ARTIFACT_CITATION_TITLE)) found.set(link.getTitle()!, link.getURL())
      }
      return [...found]
    })
    for (const [title, url] of pending) void resolvePendingCitation(title, url)
  }), [editor, resolvePendingCitation])

  function pasteCitation(event: ClipboardEvent) {
    const value = event.clipboardData?.getData('text/plain')?.trim() || ''
    if (!value || !/(?:\/u\/[^\s/]+\/(?:skills|bundles)\/[^\s/]+|\/artifacts\/[0-9a-f-]{36})$/i.test(value)) return false
    event.preventDefault()
    rememberSelection()
    const pendingTitle = PENDING_ARTIFACT_CITATION_TITLE + crypto.randomUUID()
    editor.update(() => {
      const selection = restoreSelection()
      if (!$isRangeSelection(selection)) return
      const link = $createLinkNode(value, { title: pendingTitle })
      link.append($createTextNode('Resolving artifact link…'))
      const trailingSpace = $createTextNode(' ')
      selection.insertNodes([link, trailingSpace])
      trailingSpace.selectEnd()
    })
    return true
  }

  function submitLink(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const url = safeLink(linkValue)
    if (!url) return
    editor.update(() => {
      const selection = restoreSelection()
      if (!$isRangeSelection(selection)) return
      if (selection.isCollapsed()) {
        const link = $createLinkNode(url)
        link.append($createTextNode(url))
        const trailingSpace = $createTextNode(' ')
        selection.insertNodes([link, trailingSpace])
        trailingSpace.selectEnd()
      } else {
        editor.dispatchCommand(TOGGLE_LINK_COMMAND, url)
      }
    })
    setPopover(null)
    setLinkValue('')
    editor.focus()
  }

  async function insertImage(file: File) {
    if (!/^image\/(png|jpeg|gif|webp)$/.test(file.type)) {
      setAttachmentError('Choose a PNG, JPEG, GIF or WebP image.')
      return
    }
    if (file.size > 3_000_000) {
      setAttachmentError('Choose an image up to 3 MB.')
      return
    }
    setAttachmentError('')
    const src = await readImageFile(file)
    if (!safeImage(src)) return
    editor.update(() => {
      const selection = restoreSelection()
      const image = $createImageNode(src, file.name)
      if ($isRangeSelection(selection)) selection.insertNodes([image])
      else $getRoot().append(image)
    })
    setPopover(null)
    editor.focus()
  }

  function keepEditorFocus(event: MouseEvent) {
    event.preventDefault()
  }

  return <>
    <LinkPlugin />
    <ListPlugin />
    <ArtifactCitationPastePlugin onPaste={pasteCitation} />
    <ImagePastePlugin insertImage={insertImage} rememberSelection={rememberSelection} />
    {toolbarVisible && <div className="practice-format-toolbar" role="toolbar" aria-label="Text formatting">
      <FormatButton label="Bold" pressed={formats.has('bold')} icon={<Bold />} onMouseDown={keepEditorFocus} onClick={() => formatText('bold')} />
      <FormatButton label="Italic" pressed={formats.has('italic')} icon={<Italic />} onMouseDown={keepEditorFocus} onClick={() => formatText('italic')} />
      <FormatButton label="Underline" pressed={formats.has('underline')} icon={<Underline />} onMouseDown={keepEditorFocus} onClick={() => formatText('underline')} />
      <FormatButton label="Strikethrough" pressed={formats.has('strikethrough')} icon={<Strikethrough />} onMouseDown={keepEditorFocus} onClick={() => formatText('strikethrough')} />
      <span className="practice-toolbar-divider" />
      <FormatButton label="Heading 1" pressed={blockType === 'h1'} icon={<Heading1 />} onMouseDown={keepEditorFocus} onClick={() => setBlock('h1')} />
      <FormatButton label="Heading 2" pressed={blockType === 'h2'} icon={<Heading2 />} onMouseDown={keepEditorFocus} onClick={() => setBlock('h2')} />
      <FormatButton label="Heading 3" pressed={blockType === 'h3'} icon={<Heading3 />} onMouseDown={keepEditorFocus} onClick={() => setBlock('h3')} />
      <FormatButton label="Bulleted list" pressed={listType === 'bullet'} icon={<List />} onMouseDown={keepEditorFocus} onClick={() => toggleList('bullet')} />
      <FormatButton label="Numbered list" pressed={listType === 'number'} icon={<ListOrdered />} onMouseDown={keepEditorFocus} onClick={() => toggleList('number')} />
      <FormatButton label="Quote" pressed={blockType === 'quote'} icon={<Quote />} onMouseDown={keepEditorFocus} onClick={() => setBlock('quote')} />
      <FormatButton label="Inline code" pressed={formats.has('code')} icon={<Code />} onMouseDown={keepEditorFocus} onClick={() => formatText('code')} />
      <FormatButton label="Code block" pressed={blockType === 'code'} icon={<CodeXml />} onMouseDown={keepEditorFocus} onClick={() => setBlock('code')} />
      <FormatButton label="Divider" icon={<Minus />} onMouseDown={keepEditorFocus} onClick={() => {
        rememberSelection()
        editor.update(() => {
        restoreSelection()
        const rule = $createHorizontalRuleNode()
        const selection = $getSelection()
        if ($isRangeSelection(selection)) selection.insertNodes([rule])
        else $getRoot().append(rule)
        })
      }} />
      <FormatButton label="Add link" icon={<Link2 />} onMouseDown={keepEditorFocus} onClick={() => openPopover('link')} />
    </div>}
    {popover === 'link' && <form className="practice-link-popover" onSubmit={submitLink}>
      <input autoFocus aria-label="Link URL" value={linkValue} onChange={event => setLinkValue(event.target.value)} placeholder="https://example.com" />
      <button type="submit">Apply link</button>
    </form>}
    <div className="practice-editor-field">
      {children}
    </div>
    <div className="practice-editor-insertbar">
      <button type="button" aria-label="Add image" title="Add image" onMouseDown={event => { keepEditorFocus(event); rememberSelection() }} onClick={() => { rememberSelection(); fileRef.current?.click() }}><Plus /></button>
      <button type="button" aria-label="Toggle formatting toolbar" aria-pressed={toolbarVisible} title="Toggle formatting toolbar" onMouseDown={keepEditorFocus} onClick={() => setToolbarVisible(value => !value)}><Type /></button>
      <PopoverPrimitive.Root open={popover === 'emoji'} onOpenChange={open => {
        if (open) rememberSelection()
        setPopover(open ? 'emoji' : null)
      }}>
        <PopoverPrimitive.Trigger asChild>
          <button type="button" aria-label="Insert emoji" title="Insert emoji" onMouseDown={keepEditorFocus}><Smile /></button>
        </PopoverPrimitive.Trigger>
        <PopoverPrimitive.Portal>
          <PopoverPrimitive.Content className="practice-emoji-picker" aria-label="Choose emoji" side="top" sideOffset={4} collisionPadding={8}
            onCloseAutoFocus={event => event.preventDefault()} onEscapeKeyDown={() => editor.focus()}>
            <Suspense fallback={<span role="status">Loading emoji…</span>}>
              <EmojiPicker theme={document.documentElement.classList.contains('dark') ? 'dark' : 'light'} width="100%" height="100%" previewConfig={{ showPreview: false }} onEmojiClick={({ emoji }) => insertEmoji(emoji)} />
            </Suspense>
          </PopoverPrimitive.Content>
        </PopoverPrimitive.Portal>
      </PopoverPrimitive.Root>
      <button type="button" aria-label="Mention profile" aria-expanded={popover === 'mention'} title="Mention profile" onMouseDown={keepEditorFocus} onClick={() => openPopover('mention')}><AtSign /></button>
      <input ref={fileRef} type="file" accept="image/png,image/jpeg,image/gif,image/webp" hidden onChange={event => {
        const file = event.target.files?.[0]
        if (file) void insertImage(file)
        event.currentTarget.value = ''
      }} />
      {attachmentError && <span className="practice-attachment-error" role="alert">{attachmentError}</span>}
      {popover === 'mention' && <div className="practice-mention-picker">
        <input autoFocus aria-label="Search profiles" placeholder="Search profiles…" value={query} onChange={event => setQuery(event.target.value)} />
        <div role="listbox" aria-label="Profiles">{profiles.map(profile => <button key={profile.id} type="button" role="option" onMouseDown={keepEditorFocus} onClick={() => insertMention(profile)}>{profile.display_name}</button>)}{!profiles.length && <span>No profiles found</span>}</div>
      </div>}
      {artifactOptions.length > 0 && <div className="practice-artifact-picker" role="listbox" aria-label="Skills and Bundles">{artifactOptions.map((item, index) => <button key={item.id} type="button" role="option" aria-selected={index === activeArtifactOption} onMouseDown={keepEditorFocus} onClick={() => insertArtifactCitation(item)}><strong>{item.title}</strong><span>{item.label}</span></button>)}</div>}
    </div>
  </>
}

function FormatButton({ label, pressed, icon, onMouseDown, onClick }: { label: string; pressed?: boolean; icon: ReactNode; onMouseDown: (event: MouseEvent) => void; onClick: () => void }) {
  return <button type="button" aria-label={label} title={label} aria-pressed={pressed} onMouseDown={onMouseDown} onClick={onClick}>{icon}</button>
}

function readImageFile(file: File) {
  return new Promise<string>((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result))
    reader.onerror = reject
    reader.readAsDataURL(file)
  })
}

function ImagePastePlugin({ insertImage, rememberSelection }: { insertImage: (file: File) => Promise<void>; rememberSelection: () => void }) {
  const [editor] = useLexicalComposerContext()
  useEffect(() => editor.registerCommand(PASTE_COMMAND, event => {
    if (!(event instanceof ClipboardEvent)) return false
    const item = Array.from(event.clipboardData?.items ?? []).find(candidate => candidate.kind === 'file' && /^image\/(png|jpeg|gif|webp)$/.test(candidate.type))
    const file = item?.getAsFile()
    if (!file) return false
    event.preventDefault()
    rememberSelection()
    void insertImage(file)
    return true
  }, COMMAND_PRIORITY_LOW), [editor, insertImage, rememberSelection])
  return null
}

function ArtifactCitationPastePlugin({ onPaste }: { onPaste: (event: ClipboardEvent) => boolean }) {
  const [editor] = useLexicalComposerContext()
  useEffect(() => {
    let removePasteListener = () => {}
    const removeRootListener = editor.registerRootListener(root => {
      removePasteListener()
      if (!root) return
      const handlePaste = (event: ClipboardEvent) => {
        if (!onPaste(event)) return
        event.stopImmediatePropagation()
      }
      root.addEventListener('paste', handlePaste, true)
      removePasteListener = () => root.removeEventListener('paste', handlePaste, true)
    })
    return () => { removePasteListener(); removeRootListener() }
  }, [editor, onPaste])
  return null
}
