import { LegacyPracticeNotes } from '../components/LegacyPracticeNotes'
import { PracticeText } from '../components/PracticeText'
import { InstallList } from '../components/MentionSetup'
import { useEffect, useState, type ReactNode } from 'react'
import { Link, useParams } from 'react-router-dom'
import Markdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { getPublicPractice, isSignificantPublicUpdate, practiceTools, publicImageUrl, type PublicPractice } from '../lib/publicApi'
import type { PracticeMention } from '../lib/mentionService'
import type { Element } from '../lib/types'
import { formatDate } from '../lib/markdown'
import { splitGuidedPracticeBody } from './guidedPracticeContent'

const practiceMarkdownComponents = {
  a: ({ href, children }: { href?: string; children?: ReactNode }) =>
    /^https?:\/\//i.test(href ?? '')
      ? <a href={href} target="_blank" rel="noopener noreferrer">{children}</a>
      : <a href={href}>{children}</a>,
}

function sourceDisplayUrl(rawUrl: string): string {
  const match = rawUrl.match(/^https?:\/\/raw\.githubusercontent\.com\/([\w.-]+)\/([\w.-]+)\/[^/]+\/.*$/)
  return match ? `https://github.com/${match[1]}/${match[2]}` : rawUrl
}

export function PracticePage() {
  const { id } = useParams<{ id: string }>()
  const [practice, setPractice] = useState<PublicPractice | null>(null)
  const [elements, setElements] = useState<Element[]>([])
  const [mentions, setMentions] = useState<PracticeMention[]>([])
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!id) return
    let active = true
    setPractice(null)
    setElements([])
    setMentions([])
    setError(null)
    getPublicPractice(id)
      .then(post => {
        if (active) {
          setPractice(post)
          setElements(post.elements ?? [])
          setMentions(post.mentions ?? [])
        }
      })
      .catch(error => {
        if (active) setError(error instanceof Error ? error.message : 'Failed to load practice')
      })
    return () => { active = false }
  }, [id])

  if (error) {
    return (
      <main className="page">
        <div className="card">
          <h1>Not found</h1>
          <p className="muted">{error}</p>
          <Link to="/">Back to the timeline</Link>
        </div>
      </main>
    )
  }

  if (!practice) {
    return (
      <main className="page">
        <p className="muted">Loading…</p>
      </main>
    )
  }

  const legacyTools = practiceTools(practice)
  const image = publicImageUrl(practice)
  const bodyParts = splitGuidedPracticeBody(practice.body)

  return (
    <main className="page">
      <article className="practice-detail">
        <Link className="practice-back" to="/">← Practices</Link>
        <h1>{practice.title}</h1>
        {practice.mention_format
          ? <p className="practice-key-message"><PracticeText text={practice.body} mentions={mentions} /></p>
          : <div className="markdown-body"><Markdown remarkPlugins={[remarkGfm]} components={practiceMarkdownComponents}>{bodyParts.opening}</Markdown></div>}
        <InstallList legacyTools={practice.mention_format ? undefined : legacyTools} mentions={mentions} title={practice.title} overrides={practice.install_overrides} />
        {image && <img className="practice-image" src={image} alt="" />}
        <LegacyPracticeNotes elements={elements} />
        {!practice.mention_format && bodyParts.closing && <div className="markdown-body practice-closing">
          <Markdown remarkPlugins={[remarkGfm]} components={practiceMarkdownComponents}>{bodyParts.closing}</Markdown>
        </div>}
        <p className="muted practice-meta">
          {practice.author?.avatar_url && (
            <img
              className="avatar avatar-sm"
              src={practice.author.avatar_url}
              alt=""
            />
          )}
          <span>
            {practice.author?.display_name || 'Unknown'} · published{' '}
            {formatDate(practice.published_at)}
            {isSignificantPublicUpdate(practice) &&
              ` · updated ${formatDate(practice.last_significant_at)}`}
            {practice.source_url && (
              <>
                {' '}· imported from{' '}
                  <a href={sourceDisplayUrl(practice.source_url)} target="_blank" rel="noreferrer">
                  {sourceDisplayUrl(practice.source_url).replace(/^https?:\/\//, '')}
                </a>
              </>
            )}
          </span>
        </p>
      </article>
    </main>
  )
}
