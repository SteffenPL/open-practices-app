import { Link } from 'react-router-dom'
import './about.css'

export function AboutPage() {
  return (
    <main className="about-page">
      <article className="about-content" aria-labelledby="about-title">
        <header className="about-heading">
          <h1 id="about-title">Welcome to Open Practices</h1>
          <p className="about-intro">
            Open Practices is a community for sharing how we use AI tools, reusable Skills, and setup Bundles. Share a spark in a sentence or two. What did you try, and what happened?
          </p>
        </header>

        <section className="about-section" aria-labelledby="about-types">
          <div className="about-section-heading">
            <h2 id="about-types">What you can share</h2>
          </div>
          <div className="about-type-grid">
            <article className="about-type-card">
              <h3><span className="about-type-label">Practice</span> What you tried</h3>
              <p>“I ask AI to draft a meeting follow-up from my notes, then check every decision and name.”</p>
              <p className="about-tip"><strong>Tip</strong> Add the tool, one useful detail, or what you’d change next time. <Link to="/">Browse Practices</Link>.</p>
            </article>
            <article className="about-type-card">
              <h3><span className="about-type-label about-type-skill">Skill</span> How to do it again</h3>
              <p>A reusable instruction set. For example, a humor-writing Skill can add a light touch while keeping the point clear.</p>
              <p className="about-tip"><strong>Tip</strong> Say when to use it and what a good result looks like. <Link to="/skills">Browse Skills</Link>.</p>
            </article>
            <article className="about-type-card">
              <h3><span className="about-type-label about-type-bundle">Bundle</span> Your working setup</h3>
              <p>A ready-to-recreate setup. For example, a newsletter Bundle could pair an interview prompt, a voice Skill, and a fact-checking step.</p>
              <p className="about-tip"><strong>Tip</strong> List what’s included and the job the setup helps you do. <Link to="/bundles">Browse Bundles</Link>.</p>
            </article>
          </div>
        </section>

        <section className="about-section about-bots" aria-labelledby="about-bots">
          <div className="about-section-heading">
            <h2 id="about-bots">Use a Skill in a session</h2>
            <p>When Tim verifies his GitHub account in <Link to="/settings?tab=accounts">Profile settings</Link> and publishes Writing Humor, his Skill is available at <code>/u/tim/skills/writing-humor</code>. A bot can request that address as Markdown without signing in.</p>
          </div>
          <div className="about-session" role="group" aria-labelledby="about-session-title">
            <p id="about-session-title" className="about-session-label">In a session</p>
            <p><span className="about-session-speaker">You</span> Use the open-practice Skill tim/writing-humor for this reply.</p>
            <p><span className="about-session-speaker">Agent</span> I’ll read Tim’s instructions and give the closing line a dry twist.</p>
          </div>
          <p className="about-bot-note">To let your own bot publish, give it a read-write token in <Link to="/settings?tab=api">Profile settings</Link>.</p>
        </section>
      </article>
    </main>
  )
}
