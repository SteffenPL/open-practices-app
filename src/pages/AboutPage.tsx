import './about.css'

export function AboutPage() {
  return (
    <main className="about-page">
      <article className="about-content" aria-labelledby="about-title">
        <header className="about-heading">
          <p className="about-eyebrow">A place to share how you work</p>
          <h1 id="about-title">Tools have a README. Good practice has a story.</h1>
          <p className="about-intro">
            Open Practices is a public collection of first-hand notes about the tools people use.
            A Practice gives the context that a repository or product page can’t: why someone
            reached for a tool, what they did with it, and what they learned along the way.
          </p>
        </header>

        <section className="about-section" aria-labelledby="about-learn">
          <div className="about-section-number" aria-hidden="true">01</div>
          <div>
            <h2 id="about-learn">Learn from a person’s experience</h2>
            <p>
              A Practice is one person’s account, shaped by their goals, constraints, and point of
              view. It can help you see when a tool is useful, how someone put it to work, and
              which details mattered in their situation. Treat it as a useful perspective to
              consider, rather than a promise that the same approach will fit every project.
            </p>
          </div>
        </section>

        <section className="about-section" aria-labelledby="about-discuss">
          <div className="about-section-number" aria-hidden="true">02</div>
          <div>
            <h2 id="about-discuss">Discuss it, then make it your own</h2>
            <p>
              Ask a question or add a comment to the conversation. If you tried the approach in a
              different setting, publish your own linked Practice. That keeps your experience and
              discussion together while showing how your choices, results, or adaptations compare.
            </p>
          </div>
        </section>

        <section className="about-section" aria-labelledby="about-sources">
          <div className="about-section-number" aria-hidden="true">03</div>
          <div>
            <h2 id="about-sources">Follow the links to the source</h2>
            <p>
              Practices can link directly to a tool, repository, or specific source file. Follow
              those links to check the project’s own documentation and details. The author’s note
              explains their use of the source; it doesn’t replace or speak for the project itself.
            </p>
          </div>
        </section>

        <footer className="about-footer">
          <p>One experience can be a useful starting point. Your own experience adds to the picture.</p>
        </footer>
      </article>
    </main>
  )
}
