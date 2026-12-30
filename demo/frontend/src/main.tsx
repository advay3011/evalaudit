import { StrictMode, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { Compare } from './Compare'
import { Home } from './Home'
import './index.css'
import { Replay } from './Replay'
import { Results } from './Results'

/** The address after the # says what to show: #/run/new-v2/run-0022 or #/compare/N10 */
function App() {
  const [address, setAddress] = useState(location.hash)
  useEffect(() => {
    const changed = () => { setAddress(location.hash); scrollTo(0, 0) }
    addEventListener('hashchange', changed)
    return () => removeEventListener('hashchange', changed)
  }, [])

  const [, page, ...rest] = address.split('/')
  const id = rest.join('/')
  return (
    <div className="mx-auto max-w-6xl px-4 pb-20 sm:px-8">
      <header className="flex items-baseline justify-between py-5">
        <a href="#/" className="text-xl font-extrabold tracking-tight">EvalAudit</a>
        <a href="#/results" className="underline underline-offset-4">Results</a>
      </header>
      <main>
        {page === 'run' ? <Replay key={id} id={id} /> : page === 'compare' && id ? <Compare id={id} /> : page === 'results' || page === 'compare' ? <Results /> : <Home />}
      </main>
    </div>
  )
}

createRoot(document.getElementById('root')!).render(<StrictMode><App /></StrictMode>)
