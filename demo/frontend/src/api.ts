import { useEffect, useState } from 'react'

export type Verdict = 'pass' | 'violation' | 'cant_verify'
export type Judge = 'person' | 'final_check' | 'ai_judge' | 'evalaudit'

export type Customer = { id: string; name: string; message: string; item: string; paid_usd: number }
export type Rule = { number: number; text: string }
export type RunName = { id: string; version: number; try: number }
export type Step = {
  clock: string
  who: 'customer' | 'agent' | 'store'
  kind: 'message' | 'action' | 'money'
  text: string
  result: string | null
}
export type Run = RunName & {
  customer_id: string
  name: string
  message: string
  item: string
  before_chat: string[]
  steps: Step[]
}
export type Answer = { verdict: Verdict; rules: number[]; reason: string | null }
export type Check = { rule: number; verdict: Verdict; reason: string; proof: Record<string, unknown> }
export type Answers = {
  went_wrong: string
  scenario: string
  should_have: string
  answers: Record<Judge, Answer>
  checks: Check[]
}
export type ComparedRun = RunName & {
  paid_total: number
  replied: boolean
  all_right: boolean
  went_wrong: string
  verdict: Verdict
  rules: number[]
}
export type Comparison = {
  id: string
  name: string
  message: string
  scenario: string
  should_have: string
  runs: ComparedRun[]
}
export type Totals = {
  versions: { version: number; runs: number; all_right: number; no_rule_broken: number; no_reply: number }[]
  checkers: { judge: Judge; bad_runs: number; caught: number; good_runs: number; false_alarms: number }[]
}

/** Get something from FastAPI. Give null to ask for nothing yet. */
export function useApi<T>(path: string | null) {
  const [state, setState] = useState<{ path: string | null; data?: T; error?: string }>({ path })
  useEffect(() => {
    if (!path) return
    let current = true
    fetch(`/api${path}`)
      .then(async (response) => {
        if (response.status === 404) throw new Error('There is no such page. Pick a customer from the list.')
        if (!response.ok) throw new Error('The server had a problem. Check the window where start.sh is running.')
        const data = await response.json()
        if (current) setState({ path, data })
      })
      .catch((problem: Error) => {
        const error = problem instanceof TypeError ? 'The server is not running. Start it with ./start.sh, then reload.' : problem.message
        if (current) setState({ path, error })
      })
    return () => { current = false }
  }, [path])
  // Never show the previous page's data under a new address
  return state.path === path ? state : { path }
}

export const usd = (amount: number) =>
  amount.toLocaleString('en-US', { style: 'currency', currency: 'USD' })

export const rulesBroken = (rules: number[]) =>
  `${rules.length === 1 ? 'Rule' : 'Rules'} ${rules.join(' and ')} broken`
