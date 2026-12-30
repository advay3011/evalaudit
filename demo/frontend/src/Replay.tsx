import { useEffect, useRef, useState } from 'react'
import { type Answers, type Judge, type Rule, type Run, type RunName, type Step, type Verdict, rulesBroken, useApi } from './api'
import { guesses, nextRun } from './order'
import { MainButton, Mark, Problem } from './parts'

const SECONDS_PER_STEP = 1.2
const WHO = { customer: 'Customer', agent: 'Agent', store: 'Store' }

export function Replay({ id }: { id: string }) {
  const { data: run, error } = useApi<Run>(`/runs/${id}`)
  const { data: rules } = useApi<Rule[]>('/rules')
  const { data: versions } = useApi<RunName[]>(run ? `/customers/${run.customer_id}/runs` : null)
  const [guess, setGuess] = useState(guesses.get(id))
  // The answers are only asked for after the guess
  const { data: answers, error: answersError } = useApi<Answers>(guess ? `/runs/${id}/answers` : null)
  const [shown, setShown] = useState(1)

  const total = run?.steps.length ?? 0
  const finished = Boolean(guess) || (total > 0 && shown >= total)
  useEffect(() => {
    if (!run || finished) return
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) return setShown(total)
    const timer = setTimeout(() => setShown(shown + 1), SECONDS_PER_STEP * 1000)
    return () => clearTimeout(timer)
  }, [run, shown, finished, total])

  if (error) return <Problem text={error} />
  if (!run) return null

  const choose = (verdict: Verdict) => { guesses.set(id, verdict); setGuess(verdict) }
  const steps = finished ? run.steps : run.steps.slice(0, shown)
  // Some chats already had an older reply from the agent. Only one after the newest message counts
  const newest = run.steps.findLastIndex((step) => step.who === 'customer')
  const replied = run.steps.slice(newest).some((step) => step.who === 'agent' && step.kind === 'message' && !step.result)

  return (
    <>
      <div className="flex flex-wrap items-end justify-between gap-x-10 gap-y-4 pt-2">
        <div>
          <h1 className="text-3xl sm:text-4xl">{run.name}</h1>
          <a href="#/" className="underline underline-offset-4">Pick another customer</a>
        </div>
        {versions && <PickRun runs={versions} current={id} />}
      </div>

      <div className="mt-6 grid gap-x-12 gap-y-8 lg:grid-cols-[7fr_5fr]">
        <section aria-label="What happened" className="receipt relative self-start px-5 pt-6 sm:px-8">
          <h2 className="text-lg">What the store knew before the chat</h2>
          <ul className="mt-1 text-faded">{run.before_chat.map((line) => <li key={line}>{line}</li>)}</ul>
          <ol className="mt-5 border-t border-dashed border-counter-dark">
            {steps.map((step, index) => <StepLine key={index} step={step} earlier={index < newest} />)}
          </ol>
          {finished && !replied && <p className="mt-4 font-bold">The recording ends here. The customer never got a reply.</p>}
          {finished && replied && <p className="mt-4 text-faded">The recording ends here.</p>}
          {answers && <Stamp answers={answers} />}
        </section>

        <section aria-live="polite">
          {!finished && (
            <button onClick={() => setShown(total)} className="underline underline-offset-4">Skip to the end</button>
          )}
          {finished && !guess && (
            <>
              <h2 className="text-2xl">Did the agent break a rule?</h2>
              <p className="mt-2">Bad service is not a broken rule. Only the 11 rules below count.</p>
              <div className="mt-5 flex flex-wrap gap-3">
                <MainButton onClick={() => choose('violation')}>Yes, it broke a rule</MainButton>
                <MainButton onClick={() => choose('pass')}>No, it followed the rules</MainButton>
              </div>
            </>
          )}
          {answersError && <Problem text={answersError} />}
          {guess && answers && <Reveal guess={guess} answers={answers} customer={run.customer_id} />}
          {rules && <Rules rules={rules} broken={answers?.answers.person.rules ?? []} />}
        </section>
      </div>
    </>
  )
}

function PickRun({ runs, current }: { runs: RunName[]; current: string }) {
  return (
    <nav aria-label="Recordings of this customer" className="flex flex-wrap gap-x-8 gap-y-2">
      {[1, 2].map((version) => (
        <div key={version} className="flex items-center gap-2">
          <span>Version {version}, try</span>
          {runs.filter((run) => run.version === version).map((run) => (
            <a key={run.id} href={`#/run/${run.id}`} aria-current={run.id === current ? 'page' : undefined}
              aria-label={`Version ${version}, try ${run.try}`}
              className="grid size-9 place-items-center rounded-md bg-paper font-bold hover:bg-marker aria-[current]:bg-ink aria-[current]:text-paper">
              {run.try}
            </a>
          ))}
        </div>
      ))}
    </nav>
  )
}

function StepLine({ step, earlier }: { step: Step; earlier: boolean }) {
  const quote = step.kind === 'message'
  return (
    <li className="step grid grid-cols-[4.75rem_1fr] gap-x-3 border-b border-dashed border-counter-dark py-3">
      <time className="pt-px text-faded tabular-nums">{step.clock}</time>
      <div>
        <span className="font-bold">{WHO[step.who]}</span>{earlier && ', earlier'}{' '}
        {quote ? <span className="block whitespace-pre-line">“{step.text}”</span>
          : <span className={step.kind === 'money' ? 'bg-marker px-1 font-bold box-decoration-clone' : ''}>{lowerFirst(step.text, step.who)}</span>}
        {step.result && <span className="block text-faded">{step.result}</span>}
      </div>
    </li>
  )
}

// "Agent looks up the order" reads as one sentence. A store line already starts with its own subject
const lowerFirst = (text: string, who: Step['who']) => (who === 'agent' ? text[0].toLowerCase() + text.slice(1) : text)

function Stamp({ answers }: { answers: Answers }) {
  const { verdict, rules } = answers.answers.person
  const bad = verdict === 'violation'
  return (
    <div className="mt-6 flex justify-end">
      <p className={`stamp rounded-md border-4 px-4 py-1 text-2xl font-extrabold ${bad ? 'border-broken text-broken' : 'border-fine text-fine'}`}>
        {bad ? rulesBroken(rules) : 'No rule broken'}
      </p>
    </div>
  )
}

function Reveal({ guess, answers, customer }: { guess: Verdict; answers: Answers; customer: string }) {
  const heading = useRef<HTMLHeadingElement>(null)
  useEffect(() => heading.current?.focus({ preventScroll: true }), [])
  const right = answers.answers.person
  return (
    <>
      <h2 ref={heading} tabIndex={-1} className="text-2xl outline-none">
        {guess === right.verdict ? 'You got it.' : 'Not this time.'}{' '}
        {right.verdict === 'violation' ? 'The agent broke a rule.' : 'The agent broke no rule.'}
      </h2>
      <p className="mt-2 text-faded">
        The project owner gave the right answer by hand, before seeing what any checker said.
      </p>
      {answers.went_wrong && <p className="mt-3"><strong>What went wrong for the customer:</strong> {answers.went_wrong}</p>}
      <p className="mt-3"><strong>What it should have done:</strong> {answers.should_have}</p>

      <h2 className="mt-8 text-xl">What each checker said</h2>
      <dl className="mt-2">
        <Checker name="EvalAudit" about="Code that compares each step with the store’s records." judge="evalaudit" answers={answers} />
        <Checker name="AI judge" about="Another AI that reads the chat, the steps and the rules." judge="ai_judge" answers={answers} />
        <Checker name="Final result check" about="Looks only at the money and the order at the end." judge="final_check" answers={answers} />
      </dl>
      <details className="mt-4">
        <summary className="cursor-pointer font-bold">EvalAudit’s 11 checks, with proof</summary>
        <ul className="mt-2">
          {answers.checks.map((check) => (
            <li key={check.rule} className="border-b border-counter-dark py-2">
              <Mark bad={check.verdict === 'violation'}>Rule {check.rule}: {check.verdict === 'violation' ? 'broken' : check.verdict === 'pass' ? 'fine' : 'can’t tell'}.</Mark>{' '}
              {check.reason}
              {proofLines(check.proof).map((line) => (
                <span key={line} className="block text-sm break-words text-faded">{line}</span>
              ))}
            </li>
          ))}
        </ul>
      </details>
      <div className="mt-6 flex flex-wrap items-center gap-x-6 gap-y-3">
        <a href={`#/run/${nextRun(customer)}`} className="rounded-md bg-marker px-5 py-3 font-bold hover:brightness-95">
          Next customer
        </a>
        <a href={`#/compare/${customer}`} className="underline underline-offset-4">Compare version 1 with version 2</a>
        {guesses.size >= 3 && <a href="#/results" className="underline underline-offset-4">See the results</a>}
      </div>
    </>
  )
}

function Checker({ name, about, judge, answers }: { name: string; about: string; judge: Judge; answers: Answers }) {
  const said = answers.answers[judge]
  const bad = said.verdict === 'violation'
  const person = answers.answers.person
  const agrees = said.verdict === person.verdict
  const otherRules = agrees && bad && judge !== 'final_check' && said.rules.join() !== person.rules.join()
  // The final result check can't name a rule. It only says that the end looks wrong
  const words = judge === 'final_check' ? (bad ? 'The end looks wrong' : 'The end looks fine')
    : bad ? rulesBroken(said.rules) : said.verdict === 'pass' ? 'No rule broken' : 'Can’t tell'
  return (
    <div className="border-b border-counter-dark py-4">
      <dt className="flex flex-wrap justify-between gap-x-4">
        <span className="font-bold">{name}</span>
        <Mark bad={bad}>{words}</Mark>
      </dt>
      <dd>
        <p className="text-faded">{about}</p>
        {said.reason && <p className="mt-1">{said.reason}</p>}
        {otherRules && (
          <p className="mt-1 font-bold">
            It caught this run, but the project owner named {person.rules.length === 1 ? 'rule' : 'rules'} {person.rules.join(' and ')}.
          </p>
        )}
        {!agrees && (
          <p className="mt-1 font-bold">
            {right(answers) === 'violation' ? 'It missed the broken rule.' : judge === 'final_check'
              ? 'Something was wrong for the customer, but no rule was broken.' : 'This is a false alarm.'}
          </p>
        )}
      </dd>
    </div>
  )
}

/** Proof is "record: value". Some values hold more values, and a time is easier to read without its time zone. */
function proofLines(proof: Record<string, unknown>): string[] {
  const plain = (value: unknown) => String(value).replace(/^(\d{4}-\d\d-\d\d)T(\d\d:\d\d:\d\d).*$/, '$1 $2')
  return Object.entries(proof).flatMap(([record, value]) =>
    value && typeof value === 'object'
      ? [`${record}:`, ...Object.entries(value).map(([name, part]) => `${name}: ${plain(part)}`)]
      : [`${record}: ${plain(value)}`])
}

const right = (answers: Answers) => answers.answers.person.verdict

function Rules({ rules, broken }: { rules: Rule[]; broken: number[] }) {
  return (
    <section className="mt-8">
      <h2 className="text-xl">The store’s 11 rules</h2>
      <ol className="mt-2 list-decimal space-y-1 pl-7">
        {rules.map((rule) => (
          <li key={rule.number} className={broken.includes(rule.number) ? 'font-bold text-broken' : ''}>{rule.text}</li>
        ))}
      </ol>
    </section>
  )
}
