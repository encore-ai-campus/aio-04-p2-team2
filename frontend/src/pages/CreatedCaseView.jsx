import { useEffect, useRef, useState } from 'react'
import Bang, { COMMUNITY_TAB } from '../components/Bang.jsx'
import CarLoader from '../components/CarLoader.jsx'
import ChartAnalysis from '../features/cases/ChartAnalysis.jsx'
import CaseTypeSelection from '../features/cases/CaseTypeSelection.jsx'
import AnalysisResultTab from '../features/cases/views/AnalysisResultTab.jsx'
import CaseHeader from '../features/cases/views/CaseHeader.jsx'
import CaseInfoTab from '../features/cases/views/CaseInfoTab.jsx'
import CaseInputScreen from '../features/cases/views/CaseInputScreen.jsx'
import DashboardTab from '../features/cases/views/DashboardTab.jsx'
import ShareTab from '../features/cases/views/ShareTab.jsx'
import TimelineFooter from '../features/cases/views/TimelineFooter.jsx'
import { caseNumberForAccidentDate } from '../features/cases/views/format.js'
import { CASE_TABS } from '../features/cases/views/tabs.js'

const EMPTY = { place: '', statement_time: '', video_time: '', photo_date: '', statement: '', estimate_date: '', doc_total: '', items: [], type_id: '', fact_overrides: {}, selected_chart_no: '' }
const EDITABLE_FIELDS = ['title', 'accident_date', 'statement', 'place', 'statement_time', 'video_time', 'photo_date']

const inputForm = view => ({
  ...Object.fromEntries(Object.entries(EMPTY).map(([key, fallback]) => [key, view.input[key] ?? fallback])),
  title: view.case.title,
  accident_date: view.case.accident_date
})

export default function CreatedCaseView({ item, onHome, onList, onCaseSaved }) {
  const [tab, setTab] = useState('대시보드')
  const [editing, setEditing] = useState(false)
  const [view, setView] = useState(null)
  const [form, setForm] = useState({ ...EMPTY, title: item.title, accident_date: item.accident_date })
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
    if (replaceForm) setForm(inputForm(result))
    return result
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

  const unsaved = useRef(false)
  const canLeave = () => !unsaved.current || window.confirm('저장하지 않은 변경이 있습니다. 저장하지 않고 이동할까요?')
  const openInput = () => {
    if (!canLeave()) return
    setForm(inputForm(view))
    setError('')
    setMessage('')
    setEditing(true)
  }
  const closeInput = () => {
    if (!canLeave()) return false
    if (!editing) return true
    if (saving) return false
    const savedForm = inputForm(view)
    const changed = EDITABLE_FIELDS.some(key => form[key] !== savedForm[key])
    if (changed && !window.confirm('저장하지 않은 수정 내용을 버릴까요?')) return false
    setForm(savedForm)
    setError('')
    setEditing(false)
    return true
  }
  const changeTab = next => {
    if (next !== tab && closeInput()) setTab(next)
  }
  const goTimeline = number => {
    if (!closeInput()) return
    setSelectedTimeline(number)
    setAnalysisSection('타임밴드')
    setTab('분석 결과')
  }
  const saveInput = async event => {
    event.preventDefault(); setSaving(true); setError(''); setMessage('')
    // Keep legacy estimate values already stored for this case; the input screen no longer edits them.
    const body = { ...form, fact_overrides: view.input.fact_overrides || {},
      doc_total: form.doc_total === '' ? null : Number(form.doc_total),
      items: form.items.filter(row => row.name.trim() || row.amount !== '').map(row => ({ name: row.name.trim(), amount: Number(row.amount) })) }
    try {
      const response = await fetch(`/api/cases/${item.id}/input`, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
      const result = await response.json()
      if (!response.ok) throw new Error(result.detail || '입력값을 저장하지 못했습니다.')
      const saved = await load(true)
      onCaseSaved(saved.case)
      setEditing(false)
      setSelectedNode(null); setMessage('사건 정보를 저장했습니다.')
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

  if (!view) return error ? <main><p role="alert" className="warn">{error}</p></main> : <CarLoader label="사건을 불러오는 중" />
  const savedCase = view.case
  const caseNumber = caseNumberForAccidentDate(savedCase, editing ? form.accident_date : savedCase.accident_date)
  const displayedAccidentDate = editing ? form.accident_date : savedCase.accident_date
  return <>
    <div className="notice">자료 정리·대조 도구입니다. 법률 자문이 아닙니다. 사건은 로그인한 계정에만 보입니다.</div>
    <CaseHeader title={savedCase.title} meta={`${caseNumber ? `${caseNumber} · ` : ''}사고일 ${displayedAccidentDate} · 사용자 사건`}
      onHome={() => { if (closeInput()) onHome() }} onList={() => { if (closeInput()) onList() }}
      bangOpen={tab === COMMUNITY_TAB} onBang={() => changeTab(tab === COMMUNITY_TAB ? '대시보드' : COMMUNITY_TAB)} />
    <nav className="tabs" role="tablist" aria-label="화면 탭">{CASE_TABS.map(name => <button key={name} role="tab" aria-selected={tab === name} className="tab" onClick={() => changeTab(name)}>{name}</button>)}</nav>
    <main className="created-main">
      {error && <p role="alert" className="warn">{error}</p>}{message && <p role="status" className="fixed">{message}</p>}
      {tab === '대시보드' && <DashboardTab item={savedCase} view={view} onInput={() => changeTab('사건 정보')} onMaterials={() => changeTab('자료 추천')} />}
      {tab === '사건 정보' && <CaseInfoTab item={savedCase} view={view} onEdit={openInput} onBack={closeInput}
        editor={editing && <CaseInputScreen item={savedCase} view={view} form={form} setForm={setForm} onSubmit={saveInput} busy={saving} />}
        typeSelection={!editing && <CaseTypeSelection caseId={item.id} analysis={view.chart_analysis} savedInput={view.input} draft={form}
          savingInput={saving} onChanged={load} onSelected={() => changeTab('자료 추천')} />} />}
      {tab === '자료 추천' && <ChartAnalysis analysis={view.chart_analysis} estimateReviews={view.estimate_reviews} caseId={item.id} onChanged={() => load(true)} onEditType={() => changeTab('사건 정보')} onDirtyChange={value => { unsaved.current = value }} loading={loadingAnalysis} progress={analysisProgress} />}
      {tab === '분석 결과' && <AnalysisResultTab item={savedCase} view={view} active={analysisSection} onChange={setAnalysisSection} selectedTimeline={selectedTimeline} selectedNode={selectedNode} onSelectNode={setSelectedNode} onTimeline={goTimeline} onConfirmNode={confirmNode} />}
      {tab === '사건 공유' && <ShareTab caseId={item.id} shareLink={shareLink} setShareLink={setShareLink} onMessage={setMessage} onError={setError} />}
      {tab === COMMUNITY_TAB && <Bang key={item.id} caseId={item.id} caseTitle={savedCase.title} />}
    </main>
    <TimelineFooter view={view} selected={selectedTimeline} onTimeline={goTimeline} onInput={() => changeTab('사건 정보')} />
  </>
}
