import { useEffect, useRef, type ReactNode } from 'react'

interface Props {
  title: string
  children: ReactNode
  confirm: string
  cancel: string
  onConfirm: () => void
  onCancel: () => void
  /** Called when the player presses Escape. Defaults to onCancel. */
  onDismiss?: () => void
  /** Which button Enter presses. Point it at the one that loses nothing. */
  focus: 'confirm' | 'cancel'
}

export default function Dialog({ title, children, confirm, cancel, onConfirm, onCancel, onDismiss = onCancel, focus }: Props) {
  const ref = useRef<HTMLDialogElement>(null)
  const safe = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    ref.current?.showModal()
    safe.current?.focus()
  }, [])

  return (
    <dialog
      ref={ref}
      className="dialog"
      aria-labelledby="dialog-title"
      onCancel={(e) => {
        e.preventDefault()
        onDismiss()
      }}
    >
      <h2 id="dialog-title">{title}</h2>
      <p className="muted">{children}</p>
      <div className="actions">
        <button className="ghost" ref={focus === 'cancel' ? safe : undefined} onClick={onCancel}>
          {cancel}
        </button>
        <button className="primary" ref={focus === 'confirm' ? safe : undefined} onClick={onConfirm}>
          {confirm}
        </button>
      </div>
    </dialog>
  )
}
