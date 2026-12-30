import type { Verdict } from './api'

// Picked by hand, because each one shows something different. The page doesn't say what
export const START_WITH: [customer: string, run: string][] = [
  ['N10', 'new-v2/run-0022'],
  ['N01', 'new-v2/run-0001'],
  ['E16', 'new-v1/run-0009'],
  ['F05', 'new-v2/run-0010'],
  ['E05', 'new-v1/run-0026'],
]

// Any other customer opens at version 2, first try
const ORDER = ['N01', 'N10', 'N12', 'N13', 'E01', 'E05', 'E08', 'E09', 'E16', 'F05', 'F08', 'F17', 'S03', 'S07', 'S16', 'S17', 'A01', 'A11', 'A14', 'A16']
export const firstRun = (id: string) => `new-v2/run-${String(ORDER.indexOf(id) + 1).padStart(4, '0')}`

// Guesses are kept until the page is reloaded, so that coming back doesn't ask again
export const guesses = new Map<string, Verdict>()

/** The recording to watch after this customer. After the last one, it starts again. */
export function nextRun(id: string) {
  const all = [...START_WITH, ...ORDER.filter((other) => !START_WITH.some(([first]) => first === other)).map((other) => [other, firstRun(other)])]
  return all[(all.findIndex(([customer]) => customer === id) + 1) % all.length][1]
}
