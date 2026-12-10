import { useEffect, useState } from 'react'
import CreatedCaseView from './pages/CreatedCaseView.jsx'
import SharedCaseView from './pages/SharedCaseView.jsx'
import { SessionBar } from './features/session/SessionBar.jsx'
import { IdentitySettings, LoginScreen, NicknameSetup } from './features/session/LoginScreen.jsx'
const SERVER_ERROR = '서버(FastAPI)에 연결하지 못했습니다. 백엔드를 먼저 켜 주십시오.'

export default function App() {
  const token = window.location.hash.match(/^#\/share\/([A-Za-z0-9_-]+)$/)?.[1]
  return token ? <SharedCaseView token={token} /> : <PrivateApp />
}

function PrivateApp() {
  const [user, setUser] = useState(undefined)
  const [list, setList] = useState(null)
  const [screen, setScreen] = useState(() => {
    const query = new URLSearchParams(window.location.search)
    return ['linked', 'unlinked', 'link_failed'].includes(query.get('auth_notice')) || query.get('auth_error') === 'email_link' ? 'account' : 'landing'
  })
  const [caseId, setCaseId] = useState(null)
  const [err, setErr] = useState('')
  useEffect(() => {
    // 503: 로그인 확인 서버가 잠시 응답하지 않음(세션은 유지됨). 서버가 보낸 안내를 그대로 보여 준다.
    fetch('/api/session').then(async r => {
      const j = await r.json().catch(() => ({}))
      if (!r.ok) { setErr(j.detail || SERVER_ERROR); return }
      setUser(j.user)
    }).catch(() => setErr(SERVER_ERROR))
  }, [])
  useEffect(() => {
    if (!user?.nickname) return
    setList(null)
    fetch('/api/cases').then(async r => {
      if (r.status === 401) { setUser(null); return null }
      const j = await r.json().catch(() => ({}))
      if (!r.ok) throw new Error(j.detail || SERVER_ERROR)
      return j
    }).then(j => j && setList(j.cases)).catch(cause => setErr(cause instanceof TypeError ? SERVER_ERROR : cause.message))
  }, [user?.id, user?.nickname])
  const switchAccount = async () => {
    await fetch('/api/session', { method: 'DELETE' })
    setUser(null); setList(null); setCaseId(null); setScreen('landing')
  }
  if (err) return <main><p className="warn">{err}</p></main>
  if (user === undefined) return <main><p>불러오는 중…</p></main>
  if (!user) return <LoginScreen onLoggedIn={setUser} />
  if (!user.nickname) return <NicknameSetup user={user} onDone={setUser} onLogout={switchAccount} />
  if (!list) return <main><p>불러오는 중…</p></main>
  const withBar = content => <><SessionBar user={user} onLogout={switchAccount} onSettings={() => setScreen('account')} />{content}</>
  const openCase = id => { setCaseId(id); setScreen('case') }
  const selected = list.find(c => c.id === caseId)
  if (screen === 'account') return withBar(<IdentitySettings user={user} onBack={() => setScreen('landing')} />)
  if (screen === 'landing') return withBar(<Landing user={user} onCreate={() => setScreen('create')} onList={() => setScreen('list')} />)
  if (screen === 'create') return withBar(<CreateCase onBack={() => setScreen('landing')} onCreated={c => {
    setList(current => [c, ...current]); openCase(c.id)
  }} />)
  if (screen === 'list' || !selected) return withBar(<CaseList list={list} user={user} onBack={() => setScreen('landing')} onCreate={() => setScreen('create')} onPickCase={openCase} />)
  const navigation = { onHome: () => setScreen('landing'), onList: () => setScreen('list') }
  const updateCase = saved => setList(current => current.map(item => item.id === saved.id ? saved : item))
  return withBar(<CreatedCaseView key={caseId} item={selected} onCaseSaved={updateCase} {...navigation} />)
}

function Landing({ user, onCreate, onList }) {
  return <div className="landing-shell">
    <div className="landing-top"><strong>DMA</strong><span>교통사고 자료 정리 도우미</span></div>
    <main className="landing-main">
      <span className="landing-kicker">사건별 자료 정리</span>
      <h1>사고 자료를 한곳에서<br />차근차근 확인하세요.</h1>
      <p>{user.name}(으)로 진행합니다. 사건을 만들거나, 기존 사건을 열어 자료와 확인할 곳을 살펴보세요.</p>
      <div className="landing-actions">
        <button className="landing-action primary" onClick={onCreate}><span>새 사건 만들기</span><small>사건명과 사고일을 입력합니다</small><span aria-hidden="true">→</span></button>
        <button className="landing-action" onClick={onList}><span>기존 사건 보기</span><small>이 계정으로 만든 사건을 선택합니다</small><span aria-hidden="true">→</span></button>
      </div>
      <p className="landing-note">새 사건에 텍스트를 입력하고 원본 파일을 올려 화면을 구성할 수 있습니다.</p>
    </main>
  </div>
}

function CreateCase({ onBack, onCreated }) {
  const [title, setTitle] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const submit = async event => {
    event.preventDefault()
    const accidentDate = new FormData(event.currentTarget).get('accident_date')
    setBusy(true); setError('')
    try {
      const response = await fetch('/api/cases', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ title, accident_date: accidentDate }) })
      if (response.status === 405) throw new Error('현재 실행 중인 서버가 이전 버전입니다. 서버를 종료하고 run.ps1로 다시 실행해 주세요.')
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || '사건을 만들지 못했습니다.')
      onCreated(data)
    } catch (cause) {
      setError(cause.message)
    } finally {
      setBusy(false)
    }
  }
  return <div className="entry-shell"><header className="entry-header"><strong>DMA · 새 사건</strong><button className="text-button" onClick={onBack}>첫 화면으로</button></header>
    <main className="entry-main"><div className="entry-card"><span className="landing-kicker">새 사건</span><h1>사건을 만듭니다</h1>
      <p className="sub">사건을 만든 뒤 사고 내용을 저장하고 유형을 선택합니다. 자료 업로드는 [자료 추천]에서 시작합니다.</p>
      <form onSubmit={submit} className="case-form">
        <label htmlFor="case-title">사건명</label><input id="case-title" value={title} onChange={e => setTitle(e.target.value)} maxLength={100} required placeholder="예: 교차로 접촉" autoFocus />
        <label htmlFor="accident-date">사고일 <span className="sub">(달력에서 선택)</span></label><input id="accident-date" name="accident_date" type="date" required onClick={e => { try { e.currentTarget.showPicker?.() } catch {} }} />
        {error && <p className="warn" role="alert">{error}</p>}
        <button className="solid-button" type="submit" disabled={busy}>{busy ? '만드는 중…' : '사건 만들기'}</button>
      </form></div></main></div>
}

function CaseList({ list, user, onBack, onCreate, onPickCase }) {
  const mine = list.filter(c => c.owner_id === user.id)
  const item = c => <button className="case-list-item" key={c.id} onClick={() => onPickCase(c.id)}><strong>{c.title}</strong><span>{c.accident_date}{c.case_number && ` · ${c.case_number}`}</span><b aria-hidden="true">→</b></button>
  return <div className="entry-shell"><header className="entry-header"><strong>DMA · 사건 목록</strong><button className="text-button" onClick={onBack}>첫 화면으로</button></header>
    <main className="entry-main case-list-main"><div className="row"><div><span className="landing-kicker">기존 사건</span><h1>어떤 사건을 열까요?</h1></div><button className="solid-button" onClick={onCreate}>새 사건 만들기</button></div>
      <section><h2>내가 만든 사건 <span className="sub">{user.name} · {mine.length}건</span></h2>
        {mine.length ? mine.map(item) : <div className="empty-list">이 계정으로 만든 사건이 없습니다.</div>}</section>
    </main></div>
}
