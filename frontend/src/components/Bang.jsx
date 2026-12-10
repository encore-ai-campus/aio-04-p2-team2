import { useEffect, useState } from 'react'
import CarLoader from './CarLoader.jsx'

const api = (path, opt) => fetch(path, opt).then(async r => { const j = await r.json(); if (!r.ok) throw new Error(j.detail || '실패'); return j })

export default function Bang({ caseId }) {
  const base = '/api/cases/' + encodeURIComponent(caseId) + '/bang'
  const [meta, setMeta] = useState(null)
  const [sec, setSec] = useState('')
  const [posts, setPosts] = useState([])
  const [text, setText] = useState('')
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    api(base).then(m => { setMeta(m); setSec(m.sections[0]) }).catch(e => setErr(e.message))
  }, [base])
  useEffect(() => {
    if (!sec) return
    setErr(''); setPosts([])
    api(base + '/' + encodeURIComponent(sec)).then(r => setPosts(r.posts)).catch(e => setErr(e.message))
  }, [base, sec])

  const send = () => {
    setBusy(true); setErr('')
    api(base + '/' + encodeURIComponent(sec), { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text }) })
      .then(r => { setPosts(r.posts); setText('') }).catch(e => setErr(e.message)).finally(() => setBusy(false))
  }

  if (!meta) return <section className="card"><h2>마방</h2>{err ? <p className="warn">{err}</p> : <CarLoader label="마방을 불러오는 중" />}</section>
  return (
    <section className="card">
      <h2>마방</h2>
      <p className="sub">사건 {caseId}의 글입니다. 다른 사건의 글은 이 화면에 표시되지 않습니다.</p>
      <p className="warn">{meta.notice}</p>
      <div className="bangtabs" role="tablist" aria-label="마방 칸">{meta.sections.map(s =>
        <button key={s} role="tab" aria-selected={sec === s} className="pick cmbtn" onClick={() => setSec(s)}>{s}</button>)}</div>

      <div style={{ marginTop: 10 }}>
        <textarea className="bangbox" rows={3} maxLength={meta.max_text} value={text} onChange={e => setText(e.target.value)}
          placeholder={`${sec}에 올릴 글 (${meta.max_text}자까지)`} aria-label={`${sec}에 올릴 글`} />
        <div className="row"><span className="sub">{text.length} / {meta.max_text}자</span>
          <button className="pick cmbtn" onClick={send} disabled={busy || !text.trim()}>{busy ? '올리는 중…' : '글 올리기'}</button></div>
      </div>
      {err && <p className="warn">{err}</p>}

      <h2 style={{ marginTop: 14 }}>{sec} 글 {posts.length}개</h2>
      {posts.map((p, i) => <div className="card" key={i} style={{ marginBottom: 8, borderStyle: p.label === '예시 글' ? 'dashed' : 'solid' }}>
        <div className="row"><span className={'badge ' + (p.label === '예시 글' ? 'none' : 'conf')}>{p.label}</span><span className="sub">{p.at}</span></div>
        <p style={{ whiteSpace: 'pre-wrap', margin: '6px 0 0' }}>{p.text}</p></div>)}
    </section>
  )
}
