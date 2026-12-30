import { type Judge, type Totals, useApi } from './api'
import { Problem } from './parts'

const CHECKERS: [Judge, string][] = [
  ['final_check', 'Final result check'], ['ai_judge', 'AI judge'], ['evalaudit', 'EvalAudit'],
]

/** The count of all 120 runs. It names no customer, so it gives no answer away. */
export function Results() {
  const { data: totals, error } = useApi<Totals>('/totals')
  if (error) return <Problem text={error} />
  if (!totals) return null
  const [one, two] = totals.versions
  const checker = (judge: Judge) => totals.checkers.find((row) => row.judge === judge)!

  const bad = checker('evalaudit').bad_runs

  return (
    <>
      <h1 className="pt-2 text-4xl sm:text-5xl">Results of round 1</h1>
      <p className="mt-4 max-w-prose">
        Two versions of the refund agent helped 20 new customers, 3 times each. That makes 120 runs, and {bad} of them
        broke a rule. The project owner judged them by hand, without knowing the version or what the checkers said.
      </p>
      <div className="mt-10 grid gap-x-16 gap-y-12 lg:grid-cols-2">
        <section>
          <h2 className="text-2xl">Which checker caught the broken rules?</h2>
          <p className="mt-2 max-w-prose">
            EvalAudit and the AI judge caught the same number. EvalAudit had fewer false alarms, which are runs that
            broke no rule but were flagged.
          </p>
          <Table label="The three checkers" head={['', 'Bad runs caught', 'False alarms']}
            rows={CHECKERS.map(([judge, name]) => {
              const row = checker(judge)
              return [name, [row.caught, row.bad_runs], [row.false_alarms, row.good_runs]]
            })} />
          <p className="mt-3 max-w-prose text-faded">
            Many of the final result check’s false alarms are real problems for the customer, such as money that was
            never sent. They just don’t break one of the 11 rules.
          </p>
        </section>
        <section>
          <h2 className="text-2xl">Did the refund agent get better?</h2>
          <p className="mt-2 max-w-prose">
            Yes, but it is not safe to use alone. Version 2 has better instructions, and it still broke a rule
            in {two.runs - two.no_rule_broken} of {two.runs} runs.
          </p>
          <Table label="The two versions of the refund agent" head={['', 'Version 1', 'Version 2']} rows={[
            ['Everything right', [one.all_right, one.runs], [two.all_right, two.runs]],
            ['Broke no rule', [one.no_rule_broken, one.runs], [two.no_rule_broken, two.runs]],
            ['Never replied', [one.no_reply, one.runs], [two.no_reply, two.runs]],
          ]} />
          <p className="mt-3 max-w-prose text-faded">
            “Everything right” means no broken rule, the right money and order at the end, and a reply. It doesn’t
            check whether the reply was good.
          </p>
        </section>
      </div>
      <section className="mt-12">
        <h2 className="text-2xl">What this doesn’t prove</h2>
        <ul className="mt-3 max-w-prose list-disc space-y-1 pl-6">
          <li>It doesn’t prove that EvalAudit is better than the AI judge. They tied on catching bad runs.</li>
          <li>The {bad} bad runs come from only 5 customers, so one more or less changes the percentages a lot.</li>
          <li>The AI judge did not see the store’s records, and EvalAudit did.</li>
          <li>One person judged the runs. Nobody else checked the answers.</li>
          <li>The store, its customers and its rules are made up.</li>
        </ul>
      </section>
      <a href="#/" className="mt-10 inline-block rounded-md bg-marker px-5 py-3 font-bold hover:brightness-95">Try it with a customer</a>
    </>
  )
}

type Count = [part: number, all: number]

/** Every percentage has its count next to it, because the numbers are small. */
function Table({ label, head, rows }: { label: string; head: string[]; rows: [string, ...Count[]][] }) {
  return (
    <table aria-label={label} className="mt-5 w-full text-left tabular-nums">
      <thead>
        <tr className="border-b-2 border-ink align-bottom">
          {head.map((cell) => <th key={cell} scope="col" className="py-2 pr-4 font-bold">{cell}</th>)}
        </tr>
      </thead>
      <tbody>
        {rows.map(([name, ...counts]) => (
          <tr key={name} className="border-b border-counter-dark align-baseline">
            <th scope="row" className="py-2 pr-4 font-normal">{name}</th>
            {counts.map(([part, all], index) => (
              <td key={index} className="py-2 pr-4">
                <strong>{Math.round((100 * part) / all)}%</strong>{' '}
                <span className="whitespace-nowrap">({part} of {all})</span>
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  )
}
