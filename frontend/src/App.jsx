import { Fragment, useEffect, useState } from 'react'
import CauseMap from './components/CauseMap.jsx'
import Bang from './components/Bang.jsx'
import Share from './components/Share.jsx'
import CreatedCaseView from './pages/CreatedCaseView.jsx'
import SharedCaseView from './pages/SharedCaseView.jsx'
import ChartAnalysis from './features/cases/ChartAnalysis.jsx'
import AnalysisTabs from './components/AnalysisTabs.jsx'
import { won } from './features/cases/views/format.js'
import { CASE_TABS } from './features/cases/views/tabs.js'
import { AccountPicker, DevSessionBar } from './features/session/DevSession.jsx'
const SERVER_ERROR = '서버(FastAPI)에 연결하지 못했습니다. 백엔드를 먼저 켜 주십시오.'
const Badge = ({ t }) => <span className={'badge ' + ({ '불일치': 'diff', '미제출': 'none', '있음': 'conf', '확정': 'conf', '없음': 'none' }[t] || '')}>{t}</span>

export default function App() {
  const token = window.location.hash.match(/^#\/share\/([A-Za-z0-9_-]+)$/)?.[1]
  return token ? <SharedCaseView token={token} /> : <PrivateApp />
}

function PrivateApp() {
  const [user, setUser] = useState(undefined)
  const [list, setList] = useState(null)
  const [screen, setScreen] = useState('landing')
  const [caseId, setCaseId] = useState(null)
  const [err, setErr] = useState('')
  useEffect(() => {
    fetch('/api/session').then(r => r.json()).then(j => setUser(j.user)).catch(() => setErr(SERVER_ERROR))
  }, [])
  useEffect(() => {
    if (!user) return
    setList(null)
    fetch('/api/cases').then(r => {
      if (r.status === 401) { setUser(null); return null }
      if (!r.ok) throw new Error()
      return r.json()
    }).then(j => j && setList(j.cases)).catch(() => setErr(SERVER_ERROR))
  }, [user?.id])
  const switchAccount = async () => {
    await fetch('/api/session', { method: 'DELETE' })
    setUser(null); setList(null); setCaseId(null); setScreen('landing')
  }
  if (err) return <main><p className="warn">{err}</p></main>
  if (user === undefined) return <main><p>불러오는 중…</p></main>
  if (!user) return <AccountPicker onPicked={setUser} />
  if (!list) return <main><p>불러오는 중…</p></main>
  const withBar = content => <><DevSessionBar user={user} onSwitch={switchAccount} />{content}</>
  const openCase = id => { setCaseId(id); setScreen('case') }
  const selected = list.find(c => c.id === caseId)
  if (screen === 'landing') return withBar(<Landing user={user} onCreate={() => setScreen('create')} onList={() => setScreen('list')} />)
  if (screen === 'create') return withBar(<CreateCase onBack={() => setScreen('landing')} onCreated={c => {
    setList(current => [c, ...current]); openCase(c.id)
  }} />)
  if (screen === 'list' || !selected) return withBar(<CaseList list={list} user={user} onBack={() => setScreen('landing')} onCreate={() => setScreen('create')} onPickCase={openCase} />)
  const navigation = { onHome: () => setScreen('landing'), onList: () => setScreen('list') }
  if (selected.kind === 'created') return withBar(<CreatedCaseView key={caseId} item={selected} {...navigation} />)
  return withBar(<CaseView key={caseId} CASE={caseId} {...navigation} />)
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
        <button className="landing-action" onClick={onList}><span>기존 사건 보기</span><small>이 계정의 사건, 공용 사건, 가상 시연 사건을 선택합니다</small><span aria-hidden="true">→</span></button>
      </div>
      <p className="landing-note">새 사건에 텍스트를 입력하고 원본 파일을 올려 화면을 구성할 수 있습니다. 로그인 대신 비밀번호 없는 개발용 계정으로 사건을 나누므로 실제 개인정보는 입력하지 마세요.</p>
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
  const mine = list.filter(c => c.kind === 'created' && c.owner_id === user.id)
  const shared = list.filter(c => c.kind === 'created' && !c.owner_id)
  const demo = list.filter(c => c.kind !== 'created')
  const item = c => <button className="case-list-item" key={c.id} onClick={() => onPickCase(c.id)}><strong>{c.title}</strong><span>{c.accident_date} · {c.id}</span><b aria-hidden="true">→</b></button>
  return <div className="entry-shell"><header className="entry-header"><strong>DMA · 사건 목록</strong><button className="text-button" onClick={onBack}>첫 화면으로</button></header>
    <main className="entry-main case-list-main"><div className="row"><div><span className="landing-kicker">기존 사건</span><h1>어떤 사건을 열까요?</h1></div><button className="solid-button" onClick={onCreate}>새 사건 만들기</button></div>
      <section><h2>내가 만든 사건 <span className="sub">{user.name} · {mine.length}건</span></h2>
        {mine.length ? mine.map(item) : <div className="empty-list">이 계정으로 만든 사건이 없습니다.</div>}</section>
      {shared.length > 0 && <section><h2>공용 사건 <span className="sub">계정 기능 전에 만든 사건 · {shared.length}건</span></h2>{shared.map(item)}</section>}
      <section><h2>가상 시연 사건 <span className="sub">{demo.length}건</span></h2>
        {demo.map(item)}</section>
    </main></div>
}

function CaseView({ CASE, onHome, onList }) {
  const [d, setD] = useState(null)
  const [chartAnalysis, setChartAnalysis] = useState(null)
  const [types, setTypes] = useState([])
  const [pick, setPick] = useState('')
  const [chk, setChk] = useState(null)
  const [confirmed, setConfirmed] = useState('')
  const [err, setErr] = useState('')
  const [ratio, setRatio] = useState(null)
  const [ratioOk, setRatioOk] = useState(false)
  const [readDoc, setReadDoc] = useState('01')
  const [readRes, setReadRes] = useState(null)
  const [readBusy, setReadBusy] = useState(false)
  const [readErr, setReadErr] = useState('')
  const [okItems, setOkItems] = useState({})
  const [tab, setTab] = useState('대시보드')
  const [analysisSection, setAnalysisSection] = useState('타임밴드')
  const [tl, setTl] = useState(null)
  const [tlOk, setTlOk] = useState({})
  const [tlSel, setTlSel] = useState(null)
  const [cm, setCm] = useState(null)
  const [cmSel, setCmSel] = useState(null)
  const [cmOk, setCmOk] = useState({})
  const goTimeline = no => { setTlSel(no); setAnalysisSection('타임밴드'); setTab('분석 결과') }
  const goNode = id => { setCmSel(id); setAnalysisSection('근인맵'); setTab('분석 결과') }
  const [seal, setSeal] = useState(null)
  useEffect(() => { fetch(`/api/cases/${CASE}/seal`).then(r => r.json()).then(setSeal).catch(() => setSeal({ rows: [], note: '해시를 불러오지 못했습니다.' })) }, [CASE])
  const [typeRes, setTypeRes] = useState(null)
  const [typeBusy, setTypeBusy] = useState(false)
  const [typeErr, setTypeErr] = useState('')
  const aiType = () => {
    setTypeBusy(true); setTypeErr(''); setTypeRes(null)
    fetch(`/api/cases/${CASE}/ai/type`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ doc_no: '01' }) })
      .then(async r => { const j = await r.json(); if (!r.ok) throw new Error(j.detail || '실패'); return j })
      .then(setTypeRes).catch(e => setTypeErr(e.message)).finally(() => setTypeBusy(false))
  }
  const [aiRatio, setAiRatio] = useState(null)
  const [aiRatioBusy, setAiRatioBusy] = useState(false)
  const [aiRatioErr, setAiRatioErr] = useState('')
  const [aiRatioOk, setAiRatioOk] = useState(false)
  const askRatio = () => {
    setAiRatioBusy(true); setAiRatioErr(''); setAiRatio(null); setAiRatioOk(false)
    fetch(`/api/cases/${CASE}/ai/ratio`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ doc_no: '01' }) })
      .then(async r => { const j = await r.json(); if (!r.ok) throw new Error(j.detail || '실패'); return j })
      .then(setAiRatio).catch(e => setAiRatioErr(e.message)).finally(() => setAiRatioBusy(false))
  }
  const aiRead = () => {
    setReadBusy(true); setReadErr(''); setReadRes(null); setOkItems({})
    fetch(`/api/cases/${CASE}/ai/read`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ doc_no: readDoc }) })
      .then(async r => { const j = await r.json(); if (!r.ok) throw new Error(j.detail || '실패'); return j })
      .then(setReadRes).catch(e => setReadErr(e.message)).finally(() => setReadBusy(false))
  }

  useEffect(() => {
    Promise.all([
      fetch(`/api/cases/${CASE}/dashboard`).then(r => r.json()),
      fetch('/api/types').then(r => r.json()),
      fetch(`/api/cases/${CASE}/ratio`).then(r => r.ok ? r.json() : null),
      fetch(`/api/cases/${CASE}/timeline`).then(r => r.ok ? r.json() : null),
      fetch(`/api/cases/${CASE}/causemap`).then(r => r.ok ? r.json() : null),
      fetch(`/api/cases/${CASE}/chart-analysis`).then(r => r.ok ? r.json() : null),
    ]).then(([dash, ty, rt, tline, cmap, chart]) => { setD(dash); setTypes(ty); setChk(dash.default_type); setPick(dash.default_type.type.id); setRatio(rt); setTl(tline); setCm(cmap); setChartAnalysis(chart) })
      .catch(() => setErr('서버(FastAPI)에 연결하지 못했습니다. 백엔드를 먼저 켜 주십시오.'))
  }, [CASE])

  const choose = id => {
    setPick(id)
    fetch(`/api/cases/${CASE}/type-check`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ type_id: id }) })
      .then(r => r.json()).then(setChk)
  }

  if (err) return <main><p className="warn">{err}</p></main>
  if (!d) return <main><p>불러오는 중…</p></main>
  const shown = confirmed ? chk : null
  const miss = chk ? chk.rows.filter(r => r.status === '없음').length : 0
  const need = chk ? chk.rows.filter(r => r.status === '확인 필요').length : 0
  return (<>
    <div className="notice">{d.notice}</div>
    <header className="workspace-header"><div><h1>DMA 대시보드 · 사건 {d.case.id} {d.case.title}</h1><span><span className="demo">가상사건 시연</span> <Badge t="미확정" /> {d.status}</span></div><div className="workspace-actions"><button className="text-button" onClick={() => setTab('마방')}>사건 마방</button><button className="text-button" onClick={onList}>사건 목록</button><button className="text-button" onClick={onHome}>첫 화면</button></div></header>
    <nav className="tabs" role="tablist" aria-label="화면 탭">{CASE_TABS.map(t =>
      <button key={t} role="tab" aria-selected={tab === t} className="tab" onClick={() => setTab(t)}>{t}</button>)}</nav>
    <main>
      {tab === '대시보드' && <>
      <div className="card row"><div><div className="sub">사건</div><strong>{d.case.id} {d.case.title}</strong><div>사고일 <strong>{d.case.accident_date}</strong></div></div>
        <div style={{ textAlign: 'right' }}>사건 1건의 자료 <strong>{d.case.documents}개</strong> · 원본 봉인(사건 정보 탭에서 해시 보기)</div></div>

      <section><h2>확인할 곳 {d.checks.length}개</h2>
        <div className="grid">{d.checks.map(c => <div className="card" key={c.title}>
          <div className="row"><strong>{c.title}</strong><Badge t={c.badge} /></div>
          <div className="big">{c.headline}</div><div>{c.body}</div><div className="sub">출처: {c.source}</div></div>)}</div></section>
      </>}

      {tab === '자료 추천' && <>
      {chartAnalysis && <><ChartAnalysis analysis={chartAnalysis} caseId={CASE} readOnly /><p className="sub">가상 시연 사건의 도표 추천은 열람용입니다. 자료 업로드와 사실 수정은 새 사건에서 사용할 수 있습니다.</p></>}
      <details className="card"><summary>기존 시연용 상위 분류·증빙 확인</summary><section className="grid grid2">
        <div className="card"><h2>사고 유형 고르기</h2><p className="sub">그 사건의 분류 정하기</p><p className="sub">AI는 사고 유형만 제안하고 확정하지 않습니다. 사람이 고릅니다.</p>
          <p><button className="pick" style={{ width: 'auto', textAlign: 'center' }} onClick={aiType} disabled={typeBusy}>{typeBusy ? '제안 받는 중…' : 'AI 제안 받기'}</button></p>
          {typeErr && <p className="warn">{typeErr}</p>}
          {typeRes && <div className="card" style={{ borderStyle: 'dashed', marginBottom: 10 }}>
            {typeRes.saved && <p className="warn">저장된 결과입니다. AI가 방금 한 것이 아니라 미리 만들어 둔 시연용 결과입니다.</p>}
            <p className="sub">AI 제안 (미확정) · 자료: {typeRes.doc} · 모델: {typeRes.model} · 버린 항목 {typeRes.rejected}개</p>
            {typeRes.candidates.length === 0 && <p>맞는 후보를 찾지 못했습니다.</p>}
            {(typeRes.rejected_items || []).map((r, n) => <p key={n} className="sub">버린 항목 {n + 1}: {r.type_id || '(없음)'} · 이유: {r.why} · AI가 쓴 인용: "{r.quote}"</p>)}
            {typeRes.candidates.map((c, n) => <div key={c.type_id} style={{ marginBottom: 8 }}>
              <strong>{n + 1}. {c.type_id} {c.type_name}</strong> <Badge t="미확정" />
              <div>{c.reason}</div><div className="sub">“{c.quote}” · 출처: {c.source}</div>
              <button className="pick" style={{ width: 'auto', textAlign: 'center' }} onClick={() => choose(c.type_id)}>이 사고 유형 보기</button></div>)}
            <p className="sub">{typeRes.note}</p></div>}
          <div role="radiogroup" aria-label="사고 유형">{types.map(t =>
            <button key={t.id} role="radio" aria-checked={pick === t.id} className="pick" onClick={() => choose(t.id)}>
              {t.id} {t.name} {t.id === d.default_type.type.id && <Badge t="미확정" />}<div className="sub">다툼의 중심: {t.focus}</div></button>)}</div></div>
        <div className="card">{chk && <>
          <h2>{chk.type.id} {chk.type.name} · 핵심 증빙</h2>
          <p className="fixed">핵심 증빙 {chk.total}개 중 {chk.have}개 있음</p>
          <table><thead><tr><th>핵심 증빙</th><th>상태</th><th>받는 곳</th></tr></thead><tbody>
            {chk.rows.map(r => <tr key={r.no}><td><strong>{r.no}</strong> {r.name}{r.fragile && <span className="warn"> ⚠ 사라질 위험</span>}{r.source && <div className="sub">{r.source}</div>}</td>
              <td><Badge t={r.status} /></td><td className="sub">{r.where}</td></tr>)}</tbody></table>
          <p className="sub">핵심 표시는 기획서의 판단이며 기관이 요구한 목록이 아닙니다. 자료 충족도는 올린 자료의 정도일 뿐 사건의 결과와 관계가 없습니다.</p>
          <button className="pick" style={{ width: 'auto', textAlign: 'center' }} onClick={() => setConfirmed(chk.type.id)}>이 사고 유형으로 확인</button>
          {shown && <p className="fixed" role="status">{shown.type.id} {shown.type.name}(으)로 확인했습니다. 자료 충족도: 핵심 증빙 {shown.total}개 중 {shown.have}개</p>}
        </>}</div>
      </section></details>
      </>}

      {tab === '분석 결과' && <AnalysisTabs active={analysisSection} onChange={setAnalysisSection} />}
      {tab === '분석 결과' && analysisSection === '계산표·추정 손해액' && <section className="card"><h2>계산표 · 추정 손해액</h2>
        <table><tbody>{d.calc.items.map(i => <tr key={i.name}><td>{i.name}</td><td className="n">{won(i.amount)}</td></tr>)}
          <tr><td>문서 합계란</td><td className="n">{won(d.calc.doc_total)}</td></tr>
          <tr><td className="fixed">프로그램 재계산</td><td className="n fixed">{won(d.calc.recount)}</td></tr>
          <tr><td className="warn">차이</td><td className="n warn">{won(Math.abs(d.calc.diff))} ({d.calc.diff_text})</td></tr></tbody></table>
        <p className="sub">{d.calc.note} 제출된 서류로 뒷받침되는 금액의 합이며 인정액이 아닙니다.</p></section>}

      {tab === '사건 정보' && <section className="card"><h2>사건 정보</h2><dl className="case-info-grid">
        <div><dt>사건명</dt><dd>{d.case.title}</dd></div><div><dt>사건 번호</dt><dd>{d.case.id}</dd></div>
        <div><dt>사고일</dt><dd>{d.case.accident_date}</dd></div><div><dt>시연 자료</dt><dd>{d.case.documents}개</dd></div>
        <div><dt>기본 사고 유형</dt><dd>{d.default_type.type.id} {d.default_type.type.name} (미확정)</dd></div>
        <div><dt>확인할 곳</dt><dd>{d.checks.length}개</dd></div>
      </dl><p className="sub">가상 시연 사건입니다. 사고 경위와 근거는 타임밴드·근인맵에서 확인할 수 있습니다.</p></section>}

      {tab === '사건 정보' && <section className="card"><h2>원본 봉인 (해시)</h2>
        <p className="sub">{seal ? seal.note : '불러오는 중…'}</p>
        {seal && <table><thead><tr><th>자료</th><th>해시(SHA-256)</th></tr></thead><tbody>{seal.rows.map(r => <tr key={r.no}><td>{r.no} {r.name}</td><td className="sub" style={{ wordBreak: 'break-all' }}>{r.hash ? r.hash : r.note}</td></tr>)}</tbody></table>}
      </section>}

      {tab === '사건 정보' && <section className="card"><div className="row"><h2>AI로 읽기 (시험)</h2><Badge t="미확정" /></div>
        <p className="sub">가상 자료만 읽습니다. AI는 글에 적힌 것만 뽑고, 원문 인용이 없는 항목은 서버가 버립니다. 사람이 [맞음]을 눌러야 확정됩니다.</p>
        <p><select value={readDoc} onChange={e => setReadDoc(e.target.value)}><option value="01">01 갑 사고경위 진술서</option><option value="03">03 정비업소 수리 견적서</option></select>{' '}
          <button className="pick" style={{ width: 'auto', textAlign: 'center' }} onClick={aiRead} disabled={readBusy}>{readBusy ? '읽는 중…' : 'AI로 읽기'}</button></p>
        {readErr && <p className="warn">{readErr}</p>}
        {readRes && <>
          {readRes.saved && <p className="warn">저장된 결과입니다. AI가 방금 한 것이 아니라 미리 만들어 둔 시연용 결과입니다.</p>}
          <p className="sub">자료: {readRes.doc} · 모델: {readRes.model} · 버린 항목 {readRes.rejected}개</p>
          <table><thead><tr><th>종류</th><th>뽑은 값</th><th>원문 인용</th><th>상태</th></tr></thead><tbody>
            {readRes.items.map((i, n) => <tr key={n}><td>{i.kind}</td><td><strong>{i.value}</strong></td><td className="sub">“{i.quote}”<div>출처: {i.source}</div></td>
              <td>{okItems[n] ? <Badge t="있음" /> : <><Badge t="미확정" /> <button className="pick" style={{ width: 'auto', textAlign: 'center' }} onClick={() => setOkItems({ ...okItems, [n]: true })}>맞음</button></>}</td></tr>)}</tbody></table>
          <p className="sub">{readRes.note}</p></>}
      </section>}

      {tab === '자료 추천' && <details className="card"><summary>기존 시연용 추정 비율</summary><div className="row"><h2>추정 비율</h2><span>{aiRatioOk ? <Badge t="있음" /> : <Badge t="미확정" />} {aiRatioOk ? '확정(사람 확인)' : '추정 · 미확정'}</span></div>
        <p className="sub">AI가 자료(01 진술서)와 기준표를 보고 비율 숫자를 제시합니다. 사람이 [맞음]을 눌러야 확정되고, 최종 판단은 변호사 또는 당사자가 합니다.</p>
        <p><button className="pick" style={{ width: 'auto', textAlign: 'center' }} onClick={askRatio} disabled={aiRatioBusy}>{aiRatioBusy ? '제시 받는 중…' : 'AI로 비율 제시'}</button></p>
        {aiRatioErr && <p className="warn">{aiRatioErr}</p>}
        {aiRatio && <div className="card" style={{ borderStyle: aiRatioOk ? 'solid' : 'dashed' }}>
          {aiRatio.saved && <p className="warn">저장된 결과입니다. AI가 방금 한 것이 아니라 미리 만들어 둔 시연용 결과입니다.</p>}
          <p className="sub">AI 제시 (미확정) · 자료: {aiRatio.doc} · 모델: {aiRatio.model}</p>
          {!aiRatio.candidate && <p>비율을 제시하지 않았습니다. 이유: {aiRatio.why}</p>}
          {aiRatio.candidate && <>
            <p className="big">갑 {aiRatio.candidate.gap} : 을 {aiRatio.candidate.eul}</p>
            <p>{aiRatio.candidate.type_no} · {aiRatio.candidate.situation}</p>
            <p>{aiRatio.candidate.reason}</p>
            <p className="sub">자료 인용: “{aiRatio.candidate.quote}” · 출처: {aiRatio.doc}</p>
            <p className="sub">기준표 출처: {aiRatio.source} 쪽 {aiRatio.candidate.page} (기본 비율)</p>
            {aiRatio.candidate.matches_table && aiRatio.candidate.same_as_lookup
              ? <p className="sub">기준표 대조: 기준표 값과 같습니다.</p>
              : <p className="warn">기준표 대조: 기준표 값과 다릅니다. 확인이 필요합니다.</p>}
            {!aiRatioOk && <button className="pick" style={{ width: 'auto', textAlign: 'center' }} onClick={() => setAiRatioOk(true)}>맞음</button>}
          </>}
          <p className="sub">{aiRatio.note}</p></div>}
        {ratio ? <p className="sub">기준표 대조값(프로그램이 기준표에서 찾은 값): 갑 {ratio.gap} : 을 {ratio.eul} · {ratio.type_no} · {ratio.source} 쪽 {ratio.page}</p>
          : <p className="sub">기준표 대조값: 이 사건의 기준표 유형은 아직 확인하지 못했습니다(미확인).</p>}
      </details>}

      {tab === '분석 결과' && analysisSection === '타임밴드' && <section className="card"><div className="row"><h2>타임밴드 (연표 상세)</h2><Badge t="미확정" /></div>
        {!tl && <p className="warn">타임밴드를 불러오지 못했습니다.</p>}
        {tl && <>
          <p className="sub">{tl.note}</p>
          <table><thead><tr><th>번호</th><th>일시</th><th>내용</th><th>출처 · 원문 인용</th><th>근인맵 노드</th><th>상태</th></tr></thead><tbody>
            {tl.items.map(i => { const g = tl.gaps.find(x => x.after === i.no); return <Fragment key={i.no}>
              <tr className={tlSel === i.no ? 'sel' : ''}><td><strong>{i.no}</strong></td><td>{i.when}<div className="sub">{i.clock}</div></td><td>{i.title}</td>
                <td className="sub">출처: {i.source}<div>{i.quote_ok ? <>원문 인용: “{i.quote}”</> : <span className="warn">{i.quote}</span>}</div></td>
                <td>{(i.node_ids || []).length ? i.node_ids.map(id => <button key={id} className="pick cmbtn" onClick={() => goNode(id)}>{id}</button>) : <span className="sub">없음</span>}</td>
                <td>{tlOk[i.no] ? <Badge t="확정" /> : <><Badge t="미확정" /> <button className="pick" style={{ width: 'auto', textAlign: 'center' }} onClick={() => setTlOk({ ...tlOk, [i.no]: true })}>맞음</button></>}</td></tr>
              {g && <tr><td colSpan={6} className="sub">↓ {g.text} ({g.basis}, 프로그램 계산)</td></tr>}</Fragment> })}</tbody></table></>}
      </section>}

      {tab === '분석 결과' && analysisSection === '근인맵' && (cm ? <CauseMap cm={cm} sel={cmSel} setSel={setCmSel} ok={cmOk} setOk={setCmOk} goTimeline={goTimeline} />
        : <section className="card"><h2>근인맵</h2><p className="warn">근인맵을 불러오지 못했습니다.</p></section>)}

      {tab === '사건 공유' && <Share d={d} tl={tl} cm={cm} tlOk={tlOk} cmOk={cmOk} aiRatio={aiRatio} aiRatioOk={aiRatioOk} chk={chk} />}

      {tab === '마방' && <Bang caseId={CASE} />}
    </main>
    <footer className="band">
      <div className="tb" role="group" aria-label="타임밴드">{!tl ? <span className="sub">타임밴드를 불러오지 못했습니다</span> : tl.items.map(i => { const g = tl.gaps.find(x => x.after === i.no); return <Fragment key={i.no}>
        <button className="dot" onClick={() => goTimeline(i.no)} aria-label={`${i.no}. ${i.title} ${i.when}`}>
          <span className={'pt' + (tlOk[i.no] ? ' ok' : '')} /><span className="lb">{i.title}</span><span className="sub">{i.when} {i.clock}</span></button>
        {g && <span className="gap" title={g.basis}>{g.text}</span>}</Fragment> })}</div>
      <span className="fixed">{chk ? `필수 항목 누락 ${miss}개 · 확인 필요 ${need}개 (${chk.type.id})` : '필수 항목 누락: 유형을 불러오는 중'}</span>
    </footer></>)
}
