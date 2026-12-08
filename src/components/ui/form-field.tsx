import { useId, type ReactElement } from 'react'
import { Label } from './label'

export function FormField({ label, hint, children }: {
  label: string
  hint?: string
  children: (props: { id: string; 'aria-describedby'?: string }) => ReactElement
}) {
  const id = useId()
  return <div className="grid min-w-0 gap-2">
    <Label htmlFor={id}>{label}</Label>
    {children({ id, 'aria-describedby': hint ? id + '-hint' : undefined })}
    {hint && <p id={id + '-hint'} className="text-sm text-muted-foreground">{hint}</p>}
  </div>
}
