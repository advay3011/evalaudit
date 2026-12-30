import type { Customer, Verdict } from './api'

// Shown first. Picked by hand, because each one shows something different. The page doesn't say what
export const START_WITH: Record<string, string> = {
  N10: 'new-v2/run-0022',
  N01: 'new-v2/run-0001',
  E16: 'new-v1/run-0009',
  F05: 'new-v2/run-0010',
  E05: 'new-v1/run-0026',
}

// Any other customer opens at version 2, first try. Those runs were saved in this order
const SAVED_ORDER = ['N01', 'N10', 'N12', 'N13', 'E01', 'E05', 'E08', 'E09', 'E16', 'F05', 'F08', 'F17', 'S03', 'S07', 'S16', 'S17', 'A01', 'A11', 'A14', 'A16']

export const firstRun = (customer: string) =>
  START_WITH[customer] ?? `new-v2/run-${String(SAVED_ORDER.indexOf(customer) + 1).padStart(4, '0')}`

/** The order on the home page: the five to start with, then everyone else by name. */
export function inOrder(customers: Customer[]) {
  const first = Object.keys(START_WITH).map((id) => customers.find((customer) => customer.id === id)!)
  return [...first, ...customers.filter((customer) => !START_WITH[customer.id])]
}

// Guesses are kept until the page is reloaded, so that coming back doesn't ask again
export const guesses = new Map<string, Verdict>()

/** The next customer without a guess, starting after this one. Undefined when all are done. */
export function nextCustomer(customers: Customer[], current: string) {
  const all = inOrder(customers)
  const here = all.findIndex((customer) => customer.id === current)
  return [...all.slice(here + 1), ...all.slice(0, here)].find((customer) => !guesses.has(firstRun(customer.id)))
}
