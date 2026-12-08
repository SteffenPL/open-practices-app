import * as AvatarPrimitive from '@radix-ui/react-avatar'

export function Avatar({ src, name, fallback, alt, className }: {
  src?: string | null
  name?: string | null
  alt?: string
  fallback?: string
  className: string
}) {
  return <AvatarPrimitive.Root data-slot="avatar" aria-hidden={alt ? undefined : true} className={className}>
    {src && <AvatarPrimitive.Image data-slot="avatar-image" src={src} alt={alt || ''} />}
    <AvatarPrimitive.Fallback data-slot="avatar-fallback">
      {fallback || name?.trim().slice(0, 1).toUpperCase() || '◉'}
    </AvatarPrimitive.Fallback>
  </AvatarPrimitive.Root>
}
