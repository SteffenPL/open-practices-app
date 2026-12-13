import { ArrowRight, BookOpen, BriefcaseBusiness, Code2, MessageCircleQuestion, PenLine, Sparkles } from 'lucide-react'
import { Link } from 'react-router-dom'
import { GlobalSearch } from '../components/GlobalSearch'
import { usePublicSession } from '../auth/usePublicSession'
import './home-page.css'

const ideas = [
  {
    title: 'Write an email in two languages',
    description: 'A reusable way to draft a reply that both readers can understand.',
    kind: 'Skill',
    time: '2 minutes to try',
    href: '/artifacts/af5ce2e1-73c1-43db-a3f4-72cb373b314e',
    icon: PenLine,
    tone: 'coral',
  },
  {
    title: 'Get a fresh review of a change',
    description: 'Ask a different model to check assumptions before work is handed off.',
    kind: 'Practice',
    time: 'Two AI models',
    href: '/practices/aad1f609-d5bb-4830-b9a5-6745626268bc',
    icon: Code2,
    tone: 'blue',
  },
  {
    title: 'Turn notes into a small web page',
    description: 'Use a Skill that fills a template and renders a self-contained HTML memo.',
    kind: 'Skill',
    time: 'Command line',
    href: '/artifacts/a09dcb93-0323-4db8-b09a-48128df327f3',
    icon: BookOpen,
    tone: 'green',
  },
]

const activities = [
  { label: 'Writing & emails', query: 'write an email in two languages', icon: PenLine },
  { label: 'Code review', query: 'independent review of code changes', icon: Code2 },
  { label: 'Agent instructions', query: 'shared agent Skills and project instructions', icon: BookOpen },
  { label: 'Tool setups', query: 'combine Skills and tools into a coding setup', icon: BriefcaseBusiness },
]

export function HomePage() {
  const { session, loading: sessionLoading } = usePublicSession()
  return <main className="home-page">
    <section className="home-hero" aria-labelledby="home-title">
      <div className="home-hero-copy">
        <span className="home-eyebrow"><Sparkles size={15} aria-hidden="true" /> Ideas from people who have tried them</span>
        <h1 id="home-title">What would you like to do better?</h1>
        <p>Find practical ways people use AI at work, at home, and in the tools they build.</p>
        <GlobalSearch variant="home" />
        <div className="home-hero-actions">
          <Link className="home-feed-link" to="/feed">Browse the latest posts <ArrowRight size={16} aria-hidden="true" /></Link>
          <Link className="home-question-link" to="/feed?compose=question"><MessageCircleQuestion size={17} aria-hidden="true" /> {sessionLoading || session?.signedIn ? 'Ask the community' : 'Ask the community · sign in to post'}</Link>
        </div>
      </div>
      <div className="home-hero-art">
        <div className="home-orbit home-orbit-one" aria-hidden="true" />
        <div className="home-orbit home-orbit-two" aria-hidden="true" />
        <Link to="/artifacts/af5ce2e1-73c1-43db-a3f4-72cb373b314e" className="home-note home-note-main" aria-label="Explore the bilingual email Skill"><span>FOR WRITING</span><strong>Translate an email</strong><i>Try the bilingual Skill</i></Link>
        <Link to="/practices/aad1f609-d5bb-4830-b9a5-6745626268bc" className="home-note home-note-side" aria-label="Explore the independent code review Practice"><span>FOR CODE</span><strong>Review a change</strong><i>Get a second opinion</i></Link>
      </div>
    </section>

    <section className="home-section home-featured" aria-labelledby="home-featured-title">
      <div className="home-section-heading">
        <div><span className="home-overline">A place to start</span><h2 id="home-featured-title">Worth trying</h2></div>
        <Link to="/feed">See everything <ArrowRight size={15} aria-hidden="true" /></Link>
      </div>
      <div className="home-idea-grid">
        {ideas.map(({ title, description, kind, time, href, icon: Icon, tone }) => <Link className={`home-idea-card home-idea-${tone}`} key={title} to={href}>
          <span className="home-idea-icon"><Icon size={20} strokeWidth={1.8} aria-hidden="true" /></span>
          <span className="home-idea-meta">{kind}<span aria-hidden="true">·</span>{time}</span>
          <strong>{title}</strong>
          <span className="home-idea-description">{description}</span>
          <span className="home-idea-action">Explore idea <ArrowRight size={15} aria-hidden="true" /></span>
        </Link>)}
      </div>
    </section>

    <section className="home-section home-activities" aria-labelledby="home-activities-title">
      <div className="home-section-heading">
        <div><span className="home-overline">Explore by activity</span><h2 id="home-activities-title">What are you working on?</h2></div>
      </div>
      <div className="home-activity-grid">
        {activities.map(({ label, query, icon: Icon }) => <Link key={label} className="home-activity-link" to={`/search?q=${encodeURIComponent(query)}`}>
          <Icon size={20} strokeWidth={1.8} aria-hidden="true" /><span>{label}</span><ArrowRight className="home-activity-arrow" size={16} aria-hidden="true" />
        </Link>)}
      </div>
    </section>

    <section className="home-bottom-note">
      <div><span className="home-overline">A community library</span><h2>Small discoveries count.</h2><p>A sentence about what worked can help someone else find their next step.</p></div>
      <Link to="/about">See how sharing works <ArrowRight size={15} aria-hidden="true" /></Link>
    </section>
  </main>
}
