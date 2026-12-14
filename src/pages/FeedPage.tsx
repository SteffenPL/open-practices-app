import { Link, useSearchParams } from 'react-router-dom'
import { Button } from '../components/ui/button'
import { useAppDataSource } from '../data/app-data-source'
import { usePublicSession } from '../auth/usePublicSession'
import { ArtifactDirectoryPage } from './ArtifactDirectoryPage'
import { TimelineFeed } from './TimelineFeed'
import './feed-page.css'

const filters = [
  { label: 'All', value: '' },
  { label: 'Questions', value: 'question' },
  { label: 'Practices', value: 'practice' },
  { label: 'Skills', value: 'skill' },
  { label: 'Bundles', value: 'bundle' },
]

export function FeedPage() {
  const [params, setParams] = useSearchParams()
  const { session, loading: sessionLoading } = usePublicSession()
  const dataSource = useAppDataSource()
  const requestedType = params.get('type') || ''
  const type = filters.some(filter => filter.value === requestedType) ? requestedType : ''
  const category = type === 'skill' || type === 'bundle' ? type : null
  const creatingCategory = params.get('new') === '1' && (type === 'skill' || type === 'bundle') ? type : null
  const openArtifactComposer = (value: 'skill' | 'bundle') => {
    setParams({ type: value, new: '1' })
  }
  const artifactAction = (value: 'skill' | 'bundle') => {
    const label = `New ${value === 'skill' ? 'Skill' : 'Bundle'}`
    if (!sessionLoading && session?.signedIn && session.profileId) {
      return <Button key={value} type="button" variant="outline" disabled={dataSource.mode === 'preview'} aria-expanded={creatingCategory === value} onClick={() => openArtifactComposer(value)}>{label}</Button>
    }
    return <Button key={value} asChild variant="outline"><a href={`/auth/google/start?create=${value}`} title="Sign in to publish">{label}</a></Button>
  }

  return <main className="timeline-page feed-page">
    <div className="feed-page-shell">
      <header className="feed-page-heading">
        <h1>Feed</h1>
        <nav className="feed-type-filters" aria-label="Filter feed by type">
          {filters.map(filter => <Link key={filter.value || 'all'} to={filter.value ? `/feed?type=${filter.value}` : '/feed'} aria-current={type === filter.value ? 'page' : undefined}>{filter.label}</Link>)}
        </nav>
      </header>
      <div className="feed-page-actions" role="group" aria-label="Create a post">
        <Button asChild className="feed-post-practice"><Link to={type === 'practice' ? '/feed?type=practice&compose=practice' : '/feed?compose=practice'}>＋ Post a practice</Link></Button>
        <Button asChild variant="outline"><Link to={type === 'question' ? '/feed?type=question&compose=question' : '/feed?compose=question'}>Ask a question</Link></Button>
        {artifactAction('skill')}
        {artifactAction('bundle')}
      </div>
      {category
        ? <ArtifactDirectoryPage key={category} category={category} />
        : <TimelineFeed key={type || 'all'} />}
    </div>
  </main>
}
