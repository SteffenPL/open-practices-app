import './timeline.css'

export function TimelineFeed() {
  return <main className="timeline-page">
    <div className="timeline-shell">
      <header className="feed-heading"><h1>Feed</h1></header>
      <section className="timeline-feed" aria-label="Practices">
        <p className="timeline-empty">No practices shared yet.</p>
      </section>
    </div>
  </main>
}
