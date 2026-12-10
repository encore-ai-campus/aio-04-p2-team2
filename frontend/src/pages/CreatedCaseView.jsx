import { useEffect, useRef, useState } from 'react'
import Bang from '../components/Bang.jsx'
import ChartAnalysis from '../features/cases/ChartAnalysis.jsx'
import AnalysisResultTab from '../features/cases/views/AnalysisResultTab.jsx'
import CaseInfoTab from '../features/cases/views/CaseInfoTab.jsx'
import CaseInputScreen from '../features/cases/views/CaseInputScreen.jsx'
import DashboardTab from '../features/cases/views/DashboardTab.jsx'
import ShareTab from '../features/cases/views/ShareTab.jsx'
import TimelineFooter from '../features/cases/views/TimelineFooter.jsx'
import { CASE_TABS } from '../features/cases/views/tabs.js'

const EMPTY = { place: '', statement_time: '', video_time: '', photo_date: '', statement: '', estimate_date: '', doc_total: '', items: [], type_id: '', fact_overrides: {}, selected_chart_no: '' }

export default function CreatedCaseView({ item, onHome, onList }) {
  const [tab, setTab] = useState('대시보드')
  const [returnTab, setReturnTab] = useState('대시보드')
  const [view, setView] = useState(null)
  const [form, setForm] = useState(EMPTY)
  const [analysisSection, setAnalysisSection] = useState('타임밴드')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [selectedNode, setSelectedNode] = useState(null)
  const [selectedTimeline, setSelectedTimeline] = useState(null)
  const [shareLink, setShareLink] = useState('')
  const [loadingAnalysis, setLoadingAnalysis] = useState(false)
  const [analysisProgress, setAnalysisProgress] = useState(0)

  const load = async (replaceForm = false) => {
    const response = await fetch(`/api/cases/${item.id}/workspace`)
    if (!response.ok) throw new Error('사건 자료를 불러오지 못했습니다.')
    const result = await response.json()
    setView(result)
    if (replaceForm) setForm({ ...EMPTY, ...result.input, doc_total: result.input.doc_total ?? '' })
  }
  useEffect(() => { load(true).catch(cause => setError(cause.message)) }, [item.id])

  useEffect(() => { // 자료 추천 탭에 들어오면 최신 자료를 다시 불러오고, 진행률을 단계별로 보여준다
    if (tab !== '자료 추천') return undefined
    let alive = true
    setLoadingAnalysis(true); setAnalysisProgress(10)
    load().then(() => { if (alive) setAnalysisProgress(100) })
      .catch(cause => { if (alive) setError(cause.message) })
      .finally(() => { if (alive) setLoadingAnalysis(false) })
    return () => { alive = false; setLoadingAnalysis(false) }
  }, [tab])

  const unsaved = useRef(false)  // 자료 추천(확인 사실·견적서)에 저장하지 않은 값이 있는지
  const canLeave = () => !unsaved.current || window.confirm('저장하지 않은 변경이 있습니다. 저장하지 않고 이동할까요?')
  const go = name => { if (name !== tab && canLeave()) setTab(name) }
  const openInput = () => { if (tab !== '사건 입력' && canLeave()) { setReturnTab(tab); setTab('사건 입력') } }
  const goTimeline = number => { if (!canLeave()) return; setSelectedTimeline(number); setAnalysisSection('타임밴드'); setTab('분석 결과') }
  const saveInput = async event => {
    event.preventDefault(); setSaving(true); setError(''); setMessage('')
    // Keep legacy estimate values already stored for this case; the input screen no longer edits them.
    const body = { ...form, doc_total: form.doc_total === '' ? null : Number(form.doc_total),
      items: form.items.filter(row => row.name.trim() || row.amount !== '').map(row => ({ name: row.name.trim(), amount: Number(row.amount) })) }
    try {
      const response = await fetch(`/api/cases/${item.id}/input`, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
      const result = await response.json()
      if (!response.ok) throw new Error(result.detail || '입력값을 저장하지 못했습니다.')
      await load(true); setSelectedNode(null); setMessage('사고 내용을 저장했습니다. 이제 사고유형을 추천받을 수 있습니다.')
    } catch (cause) { setError(cause.message) } finally { setSaving(false) }
  }
  const confirmNode = async nodeId => {
    setError('')
    try {
      const response = await fetch(`/api/cases/${item.id}/causemap/nodes/${nodeId}/confirm`, { method: 'PUT' })
      if (!response.ok) throw new Error((await response.json()).detail || '노드를 확인 저장하지 못했습니다.')
      await load()
    } catch (cause) { setError(cause.message) }
  }

  if (!view) return <main><p>{error || '불러오는 중…'}</p></main>
  return <>
    <div className="notice">자료 정리·대조 도구입니다. 법률 자문이 아닙니다. 로그인 대신 비밀번호 없는 개발용 계정으로 사건을 구분합니다.</div>
    <header className="workspace-header"><div><h1>{item.title}</h1><span className="sub">{item.id} · 사고일 {item.accident_date} · 사용자 사건</span></div>
      <div className="workspace-actions"><button className="text-button" onClick={() => go('마방')}>사건 마방</button><button className="text-button" onClick={() => canLeave() && onList()}>사건 목록</button><button className="text-button" onClick={() => canLeave() && onHome()}>첫 화면</button></div></header>
    {tab !== '사건 입력' && <nav className="tabs" role="tablist" aria-label="화면 탭">{CASE_TABS.map(name => <button key={name} role="tab" aria-selected={tab === name} className="tab" onClick={() => go(name)}>{name}</button>)}</nav>}
    <main className="created-main">
      {error && <p role="alert" className="warn">{error}</p>}{message && <p role="status" className="fixed">{message}</p>}
      {tab === '대시보드' && <DashboardTab item={item} view={view} onInput={openInput} onMaterials={() => setTab('자료 추천')} />}
      {tab === '사건 입력' && <CaseInputScreen item={item} form={form} setForm={setForm} onSubmit={saveInput} busy={saving} analysis={view.chart_analysis} savedInput={view.input} onChanged={() => load(true)} onSelected={() => setTab('자료 추천')} onBack={() => setTab(returnTab)} />}
      {tab === '사건 정보' && <CaseInfoTab item={item} view={view} onEdit={openInput} />}
      {tab === '자료 추천' && <ChartAnalysis analysis={view.chart_analysis} estimateReviews={view.estimate_reviews} caseId={item.id} onChanged={() => load(true)} onEditType={openInput} onDirtyChange={value => { unsaved.current = value }} loading={loadingAnalysis} progress={analysisProgress} />}
      {tab === '분석 결과' && <AnalysisResultTab item={item} view={view} active={analysisSection} onChange={setAnalysisSection} selectedTimeline={selectedTimeline} selectedNode={selectedNode} onSelectNode={setSelectedNode} onTimeline={goTimeline} onConfirmNode={confirmNode} />}
      {tab === '사건 공유' && <ShareTab caseId={item.id} shareLink={shareLink} setShareLink={setShareLink} onMessage={setMessage} onError={setError} />}
      {tab === '마방' && <Bang caseId={item.id} />}
    </main>
    <TimelineFooter view={view} selected={selectedTimeline} onTimeline={goTimeline} onInput={openInput} />
  </>
}
