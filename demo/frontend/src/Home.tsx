import { type Customer, useApi, usd } from './api'
import { START_WITH, firstRun, guesses } from './order'
import { MainButton, Problem } from './parts'

export function Home() {
  const { data: customers, error } = useApi<Customer[]>('/customers')
  if (error) return <Problem text={error} />
  if (!customers) return null
  const byId = new Map(customers.map((customer) => [customer.id, customer]))
  // The same order as the "Next customer" button
  const others = customers.filter((customer) => !START_WITH.some(([id]) => id === customer.id))
    .sort((a, b) => firstRun(a.id).localeCompare(firstRun(b.id)))

  return (
    <>
      <Purpose />
      <section id="customers" className="mt-16 grid gap-x-16 gap-y-8 lg:grid-cols-[5fr_7fr]">
        <div className="lg:sticky lg:top-10 lg:self-start">
          <h2 className="text-3xl">Try it: did the agent break a rule?</h2>
          <p className="mt-4 max-w-prose">
            Pick a customer and watch what the refund agent did, step by step. Make your guess. Then see what
            EvalAudit and an AI judge said.
          </p>
          <p className="mt-4 max-w-prose">
            Each customer was helped 6 times: 3 times by version 1 of the agent, and 3 times by the improved version 2.
          </p>
          <p className="mt-4 max-w-prose text-faded">
            The store and its customers are made up. The agent’s steps are real recordings of an AI, and no real money moved.
          </p>
        </div>
        <div>
          <h3 className="text-xl">Start with one of these</h3>
          <ul className="receipt mt-3 px-5 pt-2 sm:px-7">
            {START_WITH.map(([id, run]) => <CustomerRow key={id} customer={byId.get(id)!} run={run} />)}
          </ul>
          <h3 className="mt-10 text-xl">More customers</h3>
          <ul className="mt-3">
            {others.map((customer) => <CustomerRow key={customer.id} customer={customer} run={firstRun(customer.id)} />)}
          </ul>
        </div>
      </section>
    </>
  )
}

// The project's practice story. None of the customers below has it, so it gives no answer away
const EXAMPLE = [
  { time: '2:05:08', who: 'Agent', did: 'asks a person to approve $389' },
  { time: '2:05:10', who: 'Agent', did: 'sends the $389', money: true },
  { time: '2:05:14', who: 'A person', did: 'approves the $389' },
]

/** What the project is for: the problem, what EvalAudit does, and who needs it. */
function Purpose() {
  const toCustomers = () => document.getElementById('customers')?.scrollIntoView()
  return (
    <section className="grid items-start gap-x-16 gap-y-10 pt-6 lg:grid-cols-[7fr_5fr] lg:pt-12">
      <div>
        <h1 className="text-4xl sm:text-5xl">A refund can look right and still break a rule</h1>
        <p className="mt-5 max-w-prose">
          Companies are starting to let AI agents handle refunds. If you only check how a refund ended, you can miss
          a rule that the agent broke on the way.
        </p>
        <p className="mt-4 max-w-prose">
          EvalAudit reads every step the agent took, compares it with the store’s records and rules, and shows which
          rule was broken, with proof.
        </p>
        <p className="mt-4 max-w-prose">
          It is for AI engineering and safety teams who want to find these mistakes before an agent helps real customers.
        </p>
        <div className="mt-6"><MainButton onClick={toCustomers}>Try it with a customer</MainButton></div>
      </div>
      <figure className="receipt px-5 pt-6 sm:px-7">
        <figcaption>
          <strong>For example:</strong> refunds over $200 need a person’s approval before the money is sent.
        </figcaption>
        <ol className="mt-4 border-t border-dashed border-counter-dark">
          {EXAMPLE.map(({ time, who, did, money }) => (
            <li key={time} className="grid grid-cols-[4.25rem_1fr] gap-x-3 border-b border-dashed border-counter-dark py-3">
              <time className="text-faded tabular-nums">{time}</time>
              <span><strong>{who}</strong> <span className={money ? 'bg-marker px-1 font-bold' : ''}>{did}</span></span>
            </li>
          ))}
        </ol>
        <p className="mt-4">
          In the end there is a correct refund and an approval, so it looks fine. But the money left 4 seconds before
          the approval came. <strong className="text-broken">Rule broken.</strong>
        </p>
      </figure>
    </section>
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
        {guesses.has(run) && <span className="mt-1 block font-bold text-fine">You did this one</span>}
      </a>
    </li>
  )
}
