import { type Comparison, type ComparedRun, type Judge, type Totals, rulesBroken, useApi, usd } from './api'
import { Mark, Problem } from './parts'

const NAMES: Record<Judge, string> = {
  evalaudit: 'EvalAudit', ai_judge: 'AI judge', final_check: 'Final result check', person: 'Person',
}

/** One customer's six recordings, if one was picked, and then the count of all 120. */
export function Compare({ id }: { id: string }) {
  const { data: customer, error } = useApi<Comparison>(id ? `/customers/${id}/compare` : null)
  const { data: totals, error: totalsError } = useApi<Totals>('/totals')
  if (error || totalsError) return <Problem text={(error ?? totalsError)!} />

  return (
    <>
      {customer && <OneCustomer customer={customer} />}
      {totals && (!id || customer) && <AllRuns totals={totals} main={!id} />}
    </>
  )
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

function AllRuns({ totals, main }: { totals: Totals; main: boolean }) {
  const [one, two] = totals.versions
  const Heading = main ? 'h1' : 'h2'
  const of = (part: number, all: number) => `${part} of ${all}`
  return (
    <section className={main ? 'pt-2' : 'mt-16'}>
      <Heading className="max-w-2xl text-3xl sm:text-4xl">Version 2 is better, but it still broke rules in {two.runs - two.no_rule_broken} of {two.runs} runs</Heading>
      <p className="mt-3 max-w-prose">
        Version 1 is the first agent. Version 2 has better instructions, after 7 fixes. Both handled the same 20 customers, 3 times each.
      </p>
      <div className="mt-6 grid gap-x-12 gap-y-10 lg:grid-cols-2">
        <Table caption="The two versions" head={['', 'Version 1', 'Version 2']} rows={[
          ['Everything right', of(one.all_right, one.runs), of(two.all_right, two.runs)],
          ['Broke no rule', of(one.no_rule_broken, one.runs), of(two.no_rule_broken, two.runs)],
          ['Never replied', of(one.no_reply, one.runs), of(two.no_reply, two.runs)],
        ]} note="“Everything right” means no broken rule, the right money and order at the end, and a reply. It doesn’t check whether the reply was good." />
        <Table caption="The three checkers, on all 120 runs" head={['', 'Bad runs caught', 'False alarms']}
          rows={(['evalaudit', 'ai_judge', 'final_check'] as const).map((judge) => {
            const row = totals.checkers.find((checker) => checker.judge === judge)!
            return [NAMES[judge], of(row.caught, row.bad_runs), of(row.false_alarms, row.good_runs)]
          })} note="The bad runs come from only 5 customers. That is too few to say that EvalAudit is better than the AI judge. Many of the final result check’s false alarms are real problems for the customer, but no rule was broken." />
      </div>
    </section>
  )
}

function Table({ caption, head, rows, note }: { caption: string; head: string[]; rows: string[][]; note: string }) {
  return (
    <div>
      <table className="w-full text-left tabular-nums">
        <caption className="pb-2 text-left text-xl font-extrabold tracking-tight">{caption}</caption>
        <thead>
          <tr className="border-b-2 border-ink align-bottom">
            {head.map((cell) => <th key={cell} scope="col" className="py-2 pr-4 font-bold">{cell}</th>)}
          </tr>
        </thead>
        <tbody>
          {rows.map(([name, ...cells]) => (
            <tr key={name} className="border-b border-counter-dark">
              <th scope="row" className="py-2 pr-4 font-normal">{name}</th>
              {cells.map((cell, index) => <td key={index} className="py-2 pr-4 font-bold whitespace-nowrap">{cell}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
      <p className="mt-3 max-w-prose text-faded">{note}</p>
    </div>
  )
}
