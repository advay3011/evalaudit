import type { ReactNode } from 'react'

export function Problem({ text }: { text: string }) {
  return (
    <p role="alert" className="mt-10 max-w-prose text-lg">
      {text} <a href="#/" className="underline underline-offset-4">Go to the customers</a>
    </p>
  )
}

export function MainButton({ onClick, children }: { onClick: () => void; children: ReactNode }) {
  return (
    <button onClick={onClick} className="rounded-md bg-marker px-5 py-3 text-left font-bold hover:brightness-95">
      {children}
    </button>
  )
}

/** Red for a broken rule, green for none. The words always say it too, so color is never needed. */
export function Mark({ bad, children }: { bad: boolean; children: ReactNode }) {
  return <span className={`font-bold ${bad ? 'text-broken' : 'text-fine'}`}>{children}</span>
}
