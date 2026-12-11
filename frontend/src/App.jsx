import { useEffect, useState } from 'react'
import CreatedCaseView from './pages/CreatedCaseView.jsx'
import SharedCaseView from './pages/SharedCaseView.jsx'
import { SessionBar } from './features/session/SessionBar.jsx'
import { completeSocialLogin, IdentitySettings, LoginScreen, NicknameSetup } from './features/session/LoginScreen.jsx'
import CarLoader from './components/CarLoader.jsx'
import Bang from './components/Bang.jsx'
import { Breadcrumb, ChevronRight, FieldError, PlusIcon } from './components/ui.jsx'
const SERVER_ERROR = '서버(FastAPI)에 연결하지 못했습니다. 백엔드를 먼저 켜 주십시오.'

// 메일의 [확인하고 로그인] 링크는 /api/auth/email/confirm 을 거쳐 토큰을 주소의 # 뒤(서버로 가지 않음)에 실어 온다.
// 여기서 바로 주소에서 지우고, 로그인 → 사건 목록까지 차 로딩바 하나로 기다린다.
const emailToken = new URLSearchParams(window.location.hash.slice(1)).get('email_confirm') || ''
if (emailToken) window.history.replaceState(null, '', window.location.pathname)
let emailConfirm = null
function confirmEmailOnce() {
  if (!emailToken) return Promise.resolve()
  emailConfirm ||= fetch('/api/auth/email/confirm', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ token_hash: emailToken }) })
    .then(async response => {
      if (!response.ok) throw new Error('verification failed')
      const result = await response.json()
      if (result.action === 'unlinked') {
        try { localStorage.setItem('dma-auth-links-updated', String(Date.now())) } catch {}
      }
      // 결과는 예전처럼 주소의 auth_notice / auth_error 로 남겨, 로그인·간편인증 관리 화면이 안내를 띄운다.
      window.history.replaceState(null, '', result.action === 'unlinked' ? '/?auth_notice=unlinked' : '/')
    })
    .catch(() => window.history.replaceState(null, '', '/?auth_error=email_link'))
  return emailConfirm
}
const screenFromQuery = () => {
  const query = new URLSearchParams(window.location.search)
  return ['linked', 'unlinked', 'link_failed'].includes(query.get('auth_notice')) || query.get('auth_error') === 'email_link' ? 'account' : 'landing'
}

const Waiting = () => <div className="login-shell"><CarLoader /></div>
function ErrorScreen({ message }) {
  return <div className="login-shell"><main className="status-main"><div className="status-card" role="alert">
    <strong className="warn">{message}</strong><button className="cmbtn" onClick={() => window.location.reload()}>다시 시도</button></div></main></div>
}

export default function App() {
  const sharedPost = window.location.hash.match(/^#\/post\/([A-Za-z0-9_-]+)(?:\?comment=((?:example-)?[1-9][0-9]*))?$/)
  if (sharedPost) return <main className="created-main"><Bang key={sharedPost[0]} postToken={sharedPost[1]} commentAnchor={sharedPost[2]} /></main>
  const token = window.location.hash.match(/^#\/share\/([A-Za-z0-9_-]+)$/)?.[1]
  return token ? <SharedCaseView token={token} /> : <PrivateApp />
}

function PrivateApp() {
  const [user, setUser] = useState(undefined)
  const [loginConfig, setLoginConfig] = useState(undefined)
  const [loginConfigError, setLoginConfigError] = useState('')
  const [list, setList] = useState(null)
  const [screen, setScreen] = useState(screenFromQuery)
  const [caseId, setCaseId] = useState(null)
  const [err, setErr] = useState('')
  const [loginError, setLoginError] = useState('')
  useEffect(() => {
    fetch('/api/auth/providers').then(async response => {
      if (!response.ok) throw new Error('인증 설정을 불러오지 못했습니다.')
      return response.json()
    }).then(setLoginConfig).catch(() => {
      setLoginConfig(null)
      setLoginConfigError('인증 설정을 불러오지 못했습니다. 잠시 후 다시 시도해 주세요.')
    })
    async function loadUser() {
      if (new URLSearchParams(window.location.search).get('auth_state')) {
        try {
          setUser(await completeSocialLogin())
          return
        } catch (cause) {
          setLoginError(cause.message)
        }
      }
      await confirmEmailOnce()
      setScreen(screenFromQuery())
      // 로그인 확인 서버가 잠시 응답하지 않으면 서버가 보낸 안내를 그대로 보여 준다.
      const r = await fetch('/api/session')
      const j = await r.json().catch(() => ({}))
      if (!r.ok) { setErr(j.detail || SERVER_ERROR); return }
      setUser(j.user)
    }
    loadUser().catch(() => setErr(SERVER_ERROR))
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
  // 상단 바는 어떤 화면이든 같은 높이로 먼저 그린다. 계정 정보는 닉네임까지 정한 로그인 뒤에만 오른쪽에 채운다.
  // 인증 확인부터 사건 목록까지 같은 로딩바 하나가 이어진다.
  const signedIn = Boolean(user?.nickname)
  const withBar = content => <><SessionBar user={signedIn ? user : null} active={screen === 'account'} onLogout={switchAccount} onSettings={() => setScreen('account')} />{content}</>
  if (err) return withBar(<ErrorScreen message={err} />)
  if (user === undefined) return withBar(<Waiting />)
  if (!user && loginConfig === undefined) return withBar(<Waiting />)
  if (!user) return withBar(<LoginScreen config={loginConfig} initialError={loginError || loginConfigError} />)
  if (!user.nickname) return withBar(<NicknameSetup user={user} onDone={setUser} onLogout={switchAccount} />)
  if (!list) return withBar(<Waiting />)
  const openCase = id => { setCaseId(id); setScreen('case') }
  const selected = list.find(c => c.id === caseId)
  if (screen === 'account') return withBar(<IdentitySettings user={user} onBack={() => setScreen('landing')} />)
  if (screen === 'landing') return withBar(<Landing cases={list.filter(c => c.owner_id === user.id)} onCreate={() => setScreen('create')} onList={() => setScreen('list')} />)
  if (screen === 'create') return withBar(<CreateCase onBack={() => setScreen('landing')} onCreated={c => {
    setList(current => [c, ...current]); openCase(c.id)
  }} />)
  if (screen === 'list' || !selected) return withBar(<CaseList list={list} user={user} onBack={() => setScreen('landing')} onCreate={() => setScreen('create')} onPickCase={openCase} />)
  const navigation = { onHome: () => setScreen('landing'), onList: () => setScreen('list') }
  const updateCase = saved => setList(current => current.map(item => item.id === saved.id ? saved : item))
  return withBar(<CreatedCaseView key={caseId} item={selected} onCaseSaved={updateCase} {...navigation} />)
}

const ActionArrow = () => <span className="la-arrow" aria-hidden="true"><svg viewBox="0 0 20 20" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"><path d="M4 10h12M11 5l5 5-5 5" /></svg></span>

function Landing({ cases, onCreate, onList }) {
  const first = cases[0]
  return <div className="landing-shell">
    <main className="landing-main">
      <h1>사건을 새로 만들거나<br />이어서 정리하세요</h1>
      <p className="landing-lead">사건마다 사고 내용과 원본 파일, 확인할 곳을 따로 모아 둡니다.</p>
      <div className="landing-actions">
        <button className="landing-action primary" onClick={onCreate}><span className="la-title">새 사건 만들기</span><ActionArrow />
          <small>사건명과 사고일을 입력합니다</small>
          <span className="la-meta">다음 단계 · 사고 내용, 사고유형, 자료 추천</span></button>
        <button className="landing-action" onClick={onList}><span className="la-title">기존 사건 보기</span><ActionArrow />
          <small>이 계정으로 만든 사건을 선택합니다</small>
          <span className="la-meta">{first ? <><strong>{cases.length}건</strong><span>·</span><span>{first.title}{cases.length > 1 && ' 등'}</span></> : '아직 만든 사건이 없습니다'}</span></button>
      </div>
      <p className="landing-note">새 사건에 텍스트를 입력하고 원본 파일을 올려 화면을 구성할 수 있습니다.</p>
    </main>
  </div>
}

function CreateCase({ onBack, onCreated }) {
  const [title, setTitle] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [missing, setMissing] = useState({})
  const submit = async event => {
    event.preventDefault()
    if (busy) return
    const accidentDate = new FormData(event.currentTarget).get('accident_date')
    const empty = { title: !title.trim() && '사건명을 적어 주세요.', date: !accidentDate && '사고일을 골라 주세요.' }
    if (empty.title || empty.date) { setMissing(empty); document.getElementById(empty.title ? 'case-title' : 'accident-date')?.focus(); return }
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
  return <div className="entry-shell"><div className="page-head"><Breadcrumb items={[{ label: '첫 화면', onClick: onBack }, { label: '새 사건 만들기' }]} /></div>
    <main className="entry-main"><div className="entry-card"><h1>새 사건 만들기</h1>
      <p className="sub">사건을 만든 뒤 사고 내용을 저장하고 유형을 선택합니다. 자료 업로드는 [자료 추천]에서 시작합니다.</p>
      <form onSubmit={submit} className="case-form" noValidate>
        <label htmlFor="case-title">사건명</label><input id="case-title" value={title} onChange={e => { setTitle(e.target.value); setMissing(m => ({ ...m, title: '' })) }} maxLength={100} required placeholder="예: 교차로 접촉" autoFocus
          aria-invalid={missing.title ? true : undefined} aria-describedby={missing.title ? 'case-title-error' : undefined} />
        <FieldError id="case-title-error">{missing.title}</FieldError>
        <label htmlFor="accident-date">사고일 <span className="sub">(달력에서 선택)</span></label><input id="accident-date" name="accident_date" type="date" required onClick={e => { try { e.currentTarget.showPicker?.() } catch {} }}
          onChange={() => setMissing(m => ({ ...m, date: '' }))} aria-invalid={missing.date ? true : undefined} aria-describedby={missing.date ? 'accident-date-error' : undefined} />
        <FieldError id="accident-date-error">{missing.date}</FieldError>
        {error && <p className="warn" role="alert">{error}</p>}
        <button className="solid-button" type="submit" disabled={busy}>{busy ? '만드는 중…' : '사건 만들기'}</button>
      </form></div></main></div>
}

function CaseList({ list, user, onBack, onCreate, onPickCase }) {
  const mine = list.filter(c => c.owner_id === user.id)
  const item = c => <button type="button" className="list-row" key={c.id} onClick={() => onPickCase(c.id)}>
    <span className="list-row-main"><span className="list-row-title">{c.title}</span><span className="list-row-meta">사고일 {c.accident_date}{c.case_number && ` · ${c.case_number}`}</span></span><ChevronRight /></button>
  return <div className="entry-shell"><div className="page-head"><Breadcrumb items={[{ label: '첫 화면', onClick: onBack }, { label: '사건 목록' }]} /></div>
    <main className="entry-main case-list-main"><div className="card-head"><div><h1>사건 목록</h1><p className="sub" style={{ margin: '8px 0 0' }}>내가 만든 사건 {mine.length}건</p></div><button className="solid-button" onClick={onCreate}><PlusIcon />새 사건 만들기</button></div>
      {mine.length ? <div className="list-card">{mine.map(item)}</div> : <div className="empty-list" style={{ marginTop: 16 }}>이 계정으로 만든 사건이 없습니다.</div>}
    </main></div>
}
