import catalog from '../../server/agents.json'

const names: Record<string, string> = catalog

function AgentIcon({ id }: { id: string }) {
  if (id === 'openbot' || id === 't3') return <span className="agent-initials" aria-hidden="true">{id === 't3' ? 'T3' : 'OB'}</span>
  const baseId = id === 'claudeduet' ? 'claude' : id === 'openaidots' ? 'codex' : id
  const suffix = id === 'claudeduet' ? 'duet' : id === 'openaidots' ? 'dots' : null
  return <span className={`agent-icon${suffix ? ' agent-icon-badged' : ''}`}>
    <img width="18" height="18" src={`/agents/${baseId}.svg`} alt="" />
    {suffix && <span className="agent-icon-badge">{suffix}</span>}
  </span>
}

export function AgentIcons({ agents }: { agents?: string[] }) {
  if (!agents?.length) return null
  return <span className="agent-icons" role="group" aria-label="Used with">
    {agents.filter(id => Object.hasOwn(names, id)).map(id =>
      <span key={id} role="img" aria-label={names[id]} title={names[id]}><AgentIcon id={id} /></span>)}
  </span>
}

export function AgentPicker({ agents, onChange }: { agents: string[]; onChange: (value: string[]) => void }) {
  return <section className="agent-picker" aria-label="Agents used (optional)">
    <span className="agent-picker-label">Agents used (optional)</span>
    <div className="agent-options">
      {Object.entries(names).map(([id, name]) => {
        const selected = agents.includes(id)
        return <button key={id} type="button" aria-pressed={selected}
          onClick={() => onChange(selected ? agents.filter(key => key !== id) : [...agents, id])}>
          <AgentIcon id={id} />{name}{selected && <span aria-hidden="true">✓</span>}
        </button>
      })}
    </div>
  </section>
}
