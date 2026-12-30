import { type Comparison, type ComparedRun, rulesBroken, useApi, usd } from './api'
import { Mark, Problem } from './parts'

/** One customer's six recordings, version 1 next to version 2. This gives the answers away. */
export function Compare({ id }: { id: string }) {
  const { data: customer, error } = useApi<Comparison>(`/customers/${id}/compare`)
  if (error) return <Problem text={error} />
  return customer ? <OneCustomer customer={customer} /> : null
}

function OneCustomer({ customer }: { customer: Comparison }) {
  return (
    <section>
      <h1 className="text-3xl sm:text-4xl">{customer.name}, version 1 and version 2</h1>
      <p className="mt-3 max-w-prose">“{customer.message}”</p>
      <p className="mt-3 max-w-prose"><strong>What the agent should have done:</strong> {customer.should_have}</p>
      <div className="mt-8 grid gap-8 md:grid-cols-2">
        {[1, 2].map((version) => (
          <div key={version}>
            <h2 className="text-xl">Version {version}</h2>
            <ul className="receipt mt-3 px-5 pt-2 sm:px-7">
              {customer.runs.filter((run) => run.version === version).map((run) => <Try key={run.id} run={run} />)}
            </ul>
          </div>
        ))}
      </div>
      <a href="#/results" className="mt-8 inline-block underline underline-offset-4">See the results for all 20 customers</a>
    </section>
  )
}

function Try({ run }: { run: ComparedRun }) {
  const bad = run.verdict === 'violation'
  return (
    <li className="border-b border-dashed border-counter-dark py-4 last:border-0">
      <div className="flex flex-wrap justify-between gap-x-4">
        <strong>Try {run.try}</strong>
        <Mark bad={bad}>{bad ? rulesBroken(run.rules) : 'No rule broken'}</Mark>
      </div>
      <p>
        {run.paid_total ? `Sent ${usd(run.paid_total)}` : 'Sent no money'}
        {run.replied ? ' and replied to the customer.' : ' and never replied.'}
      </p>
      <p className="text-faded">{run.all_right ? 'Everything was right.' : run.went_wrong}</p>
      <a href={`#/run/${run.id}`} aria-label={`Watch version ${run.version}, try ${run.try}`} className="underline underline-offset-4">Watch it</a>
    </li>
  )
}
