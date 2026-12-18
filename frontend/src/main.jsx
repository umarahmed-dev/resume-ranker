import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'

const API = import.meta.env.VITE_API_URL
const TABS = { people: 'Candidates', compare: 'Compare', history: 'Upload history', add: 'Add resume', job: 'Job requirements', chat: 'Assistant' }
const Chips = ({ items, kind = '' }) => items.length
  ? items.map(s => <span key={s} className={`chip ${kind}`}>{s}</span>)
  : <span className="mute">None</span>

function App() {
  const [token, setToken] = useState(sessionStorage.getItem('t'))
  const [tab, setTab] = useState('people')
  const [rows, setRows] = useState([])
  const [sel, setSel] = useState(null)
  const [page, setPage] = useState(0)
  const [job, setJob] = useState('')
  const [picked, setPicked] = useState([])
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState(false)
  const [chat, setChat] = useState([])

  const logout = () => { sessionStorage.clear(); setToken(null); setRows([]); setChat([]); setJob(''); setPicked([]); setSel(null); setTab('people') }
  async function api(path, body, method = body ? 'POST' : 'GET') {
    const res = await fetch(API + path, { method, body: body && JSON.stringify(body),
      headers: { 'content-type': 'application/json', ...(token && { authorization: `Bearer ${token}` }) } })
    const data = await res.json()
    if (res.status === 401 && token) logout()
    if (!res.ok) throw new Error(data.error || 'Request failed.')
    return data
  }
  const run = async fn => {
    setBusy(true); setMsg('')
    try { await fn() } catch (e) { setMsg(e.message) }
    setBusy(false)
  }
  useEffect(() => { if (token) run(async () => { setJob((await api('/job')).job); setRows(await api('/resumes')) }) }, [token])

  const signIn = e => {
    e.preventDefault()
    const fields = Object.fromEntries(new FormData(e.target))
    const path = e.nativeEvent.submitter.value
    run(async () => {
      const { token } = await api(path, fields)
      sessionStorage.setItem('t', token); setToken(token)
    })
  }
  const upload = e => {
    const files = [...e.target.files]; e.target.value = ''
    run(async () => {
      for (const file of files) {
        const { url, fields, key } = await api('/upload-url', { filename: file.name })
        const form = new FormData()
        Object.entries(fields).forEach(([k, v]) => form.append(k, v))
        form.append('file', file)
        if (!(await fetch(url, { method: 'POST', body: form })).ok) throw new Error(`Upload failed: ${file.name} (max 5 MB).`)
        await api('/analyze', { key })
        setRows(await api('/resumes'))
      }
      setTab('people')
    })
  }
  const rescore = () => run(async () => { setRows(await api('/rescore', { job })); setTab('people') })
  const remove = id => run(async () => { await api('/resumes/' + id, null, 'DELETE'); setRows(await api('/resumes')) })
  const pick = id => setPicked(p => p.includes(id) ? p.filter(x => x !== id) : [...p, id].slice(-3))
  const ask = e => {
    e.preventDefault()
    const q = e.target.q.value.trim(); e.target.reset()
    if (q) run(async () => { const { reply } = await api('/chat', { message: q }); setChat(c => [...c, [q, reply]].slice(-2)) })
  }

  if (!token) return (
    <>
      <header className="top"><h1>Resume Ranker</h1></header>
      <form onSubmit={signIn} className="max-w-sm w-full mx-auto mt-10 px-4">
        <div className="card">
          <input name="email" type="email" placeholder="Email" aria-label="Email" required />
          <input name="password" type="password" placeholder="Password (8+ characters)" aria-label="Password" minLength="8" required />
          <button value="/login" disabled={busy}>Log in</button>{' '}
          <button value="/register" disabled={busy}>Create account</button>
        </div>
        <p role="status" className="text-center mt-1.5! mb-0! text-amber-700">{msg}</p>
      </form>
    </>)

  const last = Math.max(0, Math.ceil(rows.length / 4) - 1)
  const at = Math.min(page, last)
  const person = rows.find(r => r.id === sel) || rows[0]
  const compared = rows.filter(r => picked.includes(r.id))
  return (
    <>
      <header className="top">
        <h1>Resume Ranker</h1>
        <nav>{Object.entries(TABS).map(([id, label]) =>
          <button key={id} aria-current={tab === id ? 'page' : undefined} onClick={() => setTab(id)}>{label}</button>)}</nav>
        <button className="absolute right-3 top-2 text-[13px]! px-2.5! py-1!" onClick={logout}>Log out</button>
      </header>
      <p role="status" className="text-center mt-1.5! mb-0! text-amber-700">{busy ? 'Working…' : msg}</p>
      <main>
        {tab === 'people' && <>
          <h2>Candidates</h2>
          <div className="card stats">
            <div><b>{rows.length}</b>Candidates</div>
            <div><b>{rows[0]?.score ?? 0}</b>Top score</div>
            <div><b>{rows.filter(r => r.score >= 60).length}</b>Scoring 60 or more</div>
          </div>
          <div className="split">
            <div className="card">
              <table>
                <thead><tr><th>Name</th><th>Years</th><th>Score</th></tr></thead>
                <tbody>{rows.slice(at * 4, at * 4 + 4).map(r =>
                  <tr key={r.id} className={r.id === person.id ? 'on' : ''}>
                    <td><button className="name" onClick={() => setSel(r.id)}>{r.name}</button></td><td>{r.years}</td><td>{r.score}</td>
                  </tr>)}</tbody>
              </table>
              {last > 0 && <><p>Page {at + 1} of {last + 1}</p>
                <button disabled={!at} onClick={() => setPage(at - 1)}>Previous</button>{' '}
                <button disabled={at === last} onClick={() => setPage(at + 1)}>Next</button></>}
            </div>
            <div className="card">
              {person ? <>
                <h2>{person.name}</h2>
                <p className="mute">Score {person.score} of 100. {person.email} {person.phone}</p>
                <p>Matched skills</p><p><Chips items={person.matched} /></p>
                <p>Missing skills</p><p><Chips items={person.missing} kind="no" /></p>
                <button disabled={busy} onClick={() => remove(person.id)}>Remove candidate</button>
              </> : <p>No candidates yet. Add a resume to start.</p>}
            </div>
          </div>
        </>}
        {tab === 'compare' && <><h2>Compare candidates</h2>
          <div className="card">
            <p>Pick up to 3 candidates.</p>
            {rows.map(r => <label key={r.id} className="pick">
              <input type="checkbox" checked={picked.includes(r.id)} onChange={() => pick(r.id)} />{r.name}</label>)}
          </div>
          {compared.length > 1 && <div className="card wide"><table>
            <thead><tr><th></th>{compared.map(r => <th key={r.id}>{r.name}</th>)}</tr></thead>
            <tbody>
              {[['Score', r => r.score], ['Years', r => r.years],
                ['Matched', r => <Chips items={r.matched} />], ['Missing', r => <Chips items={r.missing} kind="no" />],
                ['All skills', r => r.skills.join(', ') || 'None']].map(([label, show]) =>
                <tr key={label}><th>{label}</th>{compared.map(r => <td key={r.id}>{show(r)}</td>)}</tr>)}
            </tbody>
          </table></div>}
        </>}
        {tab === 'history' && <><h2>Upload history</h2><div className="card wide">
          {rows.length ? <table>
            <thead><tr><th>Uploaded</th><th>File</th><th>Candidate</th><th>Score</th></tr></thead>
            <tbody>{[...rows].sort((a, b) => b.uploaded - a.uploaded).map(r =>
              <tr key={r.id}><td>{new Date(r.uploaded * 1000).toLocaleString()}</td><td>{r.file}</td><td>{r.name}</td><td>{r.score}</td></tr>)}</tbody>
          </table> : <p>No uploads yet. Add a resume to start.</p>}
        </div></>}
        {tab === 'add' && <><h2>Add resume</h2><div className="card">
          <p>PDF or DOCX, up to 5 MB each.</p>
          <input type="file" accept=".pdf,.docx" aria-label="Resume files" multiple disabled={busy} onChange={upload} />
        </div></>}
        {tab === 'job' && <><h2>Job requirements</h2><div className="card">
          <textarea rows="5" aria-label="Required skills" value={job} onChange={e => setJob(e.target.value)} />
          <button disabled={busy} onClick={rescore}>Update scores</button>
        </div></>}
        {tab === 'chat' && <><h2>Assistant</h2><div className="card">
          <div id="log" aria-live="polite">{chat.map(([q, a], i) => <p key={i}><b>{q}</b><br />{a}</p>)}</div>
          <form onSubmit={ask}><input name="q" aria-label="Question" placeholder="Who knows Python?" /><button disabled={busy}>Ask</button></form>
        </div></>}
      </main>
    </>)
}
createRoot(document.getElementById('root')).render(<App />)
