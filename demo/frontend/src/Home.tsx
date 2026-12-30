import { type Customer, useApi, usd } from './api'
import { START_WITH, firstRun } from './order'
import { Problem } from './parts'

export function Home() {
  const { data: customers, error } = useApi<Customer[]>('/customers')
  if (error) return <Problem text={error} />
  if (!customers) return null
  const byId = new Map(customers.map((customer) => [customer.id, customer]))
  const others = customers.filter((customer) => !START_WITH.some(([id]) => id === customer.id))

  return (
    <div className="grid gap-x-16 gap-y-10 pt-6 lg:grid-cols-[5fr_7fr] lg:pt-12">
      <div className="lg:sticky lg:top-10 lg:self-start">
        <h1 className="text-4xl sm:text-5xl">An AI handled these refunds. Did it break a rule?</h1>
        <p className="mt-5 max-w-prose">
          Pick a customer and watch what the refund agent did, step by step. Make your guess. Then see what
          EvalAudit and an AI judge said.
        </p>
        <p className="mt-4 max-w-prose">
          EvalAudit is code that checks each step of an AI agent against a store’s 11 rules, and shows proof.
        </p>
        <p className="mt-4 max-w-prose text-faded">
          The store and its customers are made up. The agent’s steps are real recordings of an AI, and no real money moved.
        </p>
      </div>
      <div>
        <h2 className="text-xl">Start with one of these</h2>
        <ul className="receipt mt-3 px-5 pt-2 sm:px-7">
          {START_WITH.map(([id, run]) => <CustomerRow key={id} customer={byId.get(id)!} run={run} />)}
        </ul>
        <h2 className="mt-10 text-xl">More customers</h2>
        <ul className="mt-3">
          {others.map((customer) => <CustomerRow key={customer.id} customer={customer} run={firstRun(customer.id)} />)}
        </ul>
      </div>
    </div>
  )
}

function CustomerRow({ customer, run }: { customer: Customer; run: string }) {
  return (
    <li className="border-b border-dashed border-counter-dark last:border-0">
      <a href={`#/run/${run}`} className="group block py-4">
        <span className="flex justify-between gap-4 font-bold">
          <span className="group-hover:underline group-hover:underline-offset-4">{customer.name}</span>
          <span className="text-right tabular-nums">{customer.item}, {usd(customer.paid_usd)}</span>
        </span>
        <span className="mt-1 block text-faded">“{customer.message}”</span>
      </a>
    </li>
  )
}
