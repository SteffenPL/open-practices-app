import { ArrowRight, BookOpen, BriefcaseBusiness, Code2, MessageCircleQuestion, PenLine, Sparkles, Layers3 } from 'lucide-react'
import { Link } from 'react-router-dom'
import { GlobalSearch } from '../components/GlobalSearch'
import { usePublicSession } from '../auth/usePublicSession'
import { Button } from '../components/ui/button'
import './home-page.css'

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

    <section className="home-section home-contribute" aria-labelledby="home-featured-title">
      <div className="home-section-heading">
        <div><h2 id="home-featured-title">How to contribute</h2></div>
      </div>
      <div className="home-idea-grid home-contribution-grid">
        <article className="home-idea-card home-contribution-card">
          <span className="home-idea-icon home-idea-coral"><MessageCircleQuestion size={20} aria-hidden="true" /></span>
          <h3>Ask a question</h3>
          <span className="home-idea-description">Tell people where you’re stuck and ask what worked for them.</span>
          <Button asChild variant="outline" className="home-idea-action"><Link to="/feed?type=question">Browse questions <ArrowRight size={15} aria-hidden="true" /></Link></Button>
        </article>
        <article className="home-idea-card home-contribution-card home-practice-card">
          <span className="home-idea-icon"><PenLine size={20} aria-hidden="true" /></span>
          <h3>Post a practice</h3>
          <span className="home-idea-description">Describe what you tried and what happened. A sentence or two is enough.</span>
          <Button asChild className="home-idea-action home-primary-action"><Link to="/feed?type=practice">Explore practices <ArrowRight size={15} aria-hidden="true" /></Link></Button>
        </article>
        <article className="home-idea-card home-contribution-card">
          <span className="home-idea-icon home-idea-green"><Layers3 size={20} aria-hidden="true" /></span>
          <h3>Share your solutions</h3>
          <span className="home-idea-description">Share reusable agent instructions as a Skill, or a complete setup as a Bundle.</span>
          <div className="home-solution-actions">
            <Button asChild variant="outline"><Link to="/feed?type=skill">Explore Skills <ArrowRight size={15} aria-hidden="true" /></Link></Button>
            <Button asChild variant="outline"><Link to="/feed?type=bundle">Explore Bundles <ArrowRight size={15} aria-hidden="true" /></Link></Button>
          </div>
        </article>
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

    <section className="home-bottom-note home-welcome" aria-labelledby="welcome-title">
      <div><span className="home-overline">How it works</span><h2 id="welcome-title">A place to learn from each other</h2><p>Join a discussion with a comment, or share your own variation as a Practice. Save useful ideas with “Use it”.</p></div>
      <details className="home-agent-help"><summary>Using an agent?</summary><p>Open a public Skill and share its link with your agent. You can also <Link to="/api">connect an agent</Link> to publish on your behalf.</p></details>
    </section>
  </main>
}
