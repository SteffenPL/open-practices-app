import { CopySnippet } from './CopySnippet'
import { Button } from './ui/button'

export interface ArtifactMetadataProps {
  category: 'skill' | 'bundle'
  permalink: string
  shortPath?: string | null
  sourceUrl?: string
  owner?: boolean
}

function isSkillFileUrl(sourceUrl?: string): boolean {
  if (!sourceUrl) return false
  try {
    const source = new URL(sourceUrl)
    return source.protocol === 'https:' && source.hostname === 'github.com' &&
      /^\/[^/]+\/[^/]+\/blob\/.+\/SKILL\.md$/.test(source.pathname) && !source.search && !source.hash
  } catch {
    return false
  }
}

export function ArtifactMetadata({ category, permalink, shortPath, sourceUrl, owner }: ArtifactMetadataProps) {
  const path = shortPath || permalink
  const url = new URL(path, window.location.origin).href
  const prompt = category === 'skill'
    ? isSkillFileUrl(sourceUrl) ? `Use the skill at ${sourceUrl}` : `Use the Skill at ${url}`
    : `Follow the Bundle setup at ${url}`
  return <section aria-label="Agent prompt and links" className="my-3 grid min-w-0 gap-2">
    <CopySnippet compact text={prompt} action="Copy prompt" />
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-muted-foreground">
      <span className="min-w-0 break-all">{shortPath ? 'Short URL' : 'Permalink'} · <a href={path}>{path}</a></span>
      {sourceUrl && <Button asChild size="xs" variant="link"><a href={sourceUrl}>GitHub source</a></Button>}
      {!shortPath && owner && <Button asChild size="xs" variant="link"><a href="/#/settings?tab=accounts">Link GitHub for a short URL</a></Button>}
    </div>
  </section>
}
