import { Avatar } from './avatar'
import './bot-avatar.css'

function grayForName(name: string) {
  let hash = 0
  for (const character of name) {
    hash = (Math.imul(hash, 31) + character.codePointAt(0)!) >>> 0
  }
  const gray = 64 + hash % 51
  return `rgb(${gray} ${gray} ${gray})`
}

function initial(name: string) {
  return Array.from(name)[0].toUpperCase()
}

export function BotAvatar({ name, pictureUrl, ownerName, ownerPictureUrl, className = '' }: {
  name?: string | null
  pictureUrl?: string | null
  ownerName?: string | null
  ownerPictureUrl?: string | null
  className?: string
}) {
  const botName = name?.trim() || 'Bot'
  const ownerLabel = ownerName?.trim() || 'Owner'
  return <span className={`bot-avatar ${className}`} style={{ backgroundColor: grayForName(botName) }}>
    <Avatar className="bot-avatar-picture" src={pictureUrl} name={botName} fallback={initial(botName)} />
    <span className="bot-avatar-owner" aria-hidden="true">
      <Avatar className="bot-avatar-owner-picture" src={ownerPictureUrl} name={ownerLabel} fallback={initial(ownerLabel)} />
    </span>
  </span>
}
