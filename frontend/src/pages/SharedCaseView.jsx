import { useEffect, useState } from 'react'
import ChartAnalysis from '../features/cases/ChartAnalysis.jsx'
import AnalysisResultTab from '../features/cases/views/AnalysisResultTab.jsx'
import CaseInfoTab from '../features/cases/views/CaseInfoTab.jsx'
import DashboardTab from '../features/cases/views/DashboardTab.jsx'
import ShareTab from '../features/cases/views/ShareTab.jsx'
import Bang, { COMMUNITY_TAB } from '../components/Bang.jsx'
import CaseHeader from '../features/cases/views/CaseHeader.jsx'
import { CASE_TABS } from '../features/cases/views/tabs.js'
import CarLoader from '../components/CarLoader.jsx'

export default function SharedCaseView({ token }) {
  const [view, setView] = useState(null)
  const [tab, setTab] = useState('대시보드')
  const [analysisSection, setAnalysisSection] = useState('타임밴드')
  const [selectedNode, setSelectedNode] = useState(null)
  const [selectedTimeline, setSelectedTimeline] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => {
    fetch(`/api/shared/${encodeURIComponent(token)}`).then(async response => {
      const body = await response.json()
      if (!response.ok) throw new Error(body.detail || '공유 사건을 불러오지 못했습니다.')
      setView(body)
    }).catch(cause => setError(cause.message))
  }, [token])
  if (error) return <main><p role="alert" className="warn">{error}</p></main>
  if (!view) return <CarLoader label="공유 사건을 불러오는 중" />
  const item = view.case
  const fileBase = `/api/shared/${encodeURIComponent(token)}/files`
  const goTimeline = number => { setSelectedTimeline(number); setAnalysisSection('타임밴드') }
  return <>
    <div className="notice">공유받은 사건의 정보와 자료는 읽기 전용입니다. 공유자 소통공간에서는 {view.share_label || '공유자'} 이름으로 글과 댓글을 작성할 수 있습니다.</div>
    <CaseHeader title={item.title} meta={`사고일 ${item.accident_date} · 공유 열람`} badge={<span className="badge">읽기 전용</span>}
      bangOpen={tab === COMMUNITY_TAB} onBang={() => setTab(tab === COMMUNITY_TAB ? '대시보드' : COMMUNITY_TAB)} />
    <nav className="tabs" role="tablist" aria-label="공유 사건 탭">{CASE_TABS.map(name => <button key={name} className="tab" role="tab" aria-selected={tab === name} onClick={() => setTab(name)}>{name}</button>)}</nav>
    <main className="created-main">
      {tab === '대시보드' && <DashboardTab item={item} view={view} readOnly />}
      {tab === '사건 정보' && <CaseInfoTab item={item} view={view} fileBase={fileBase} readOnly />}
      {tab === '자료 추천' && <ChartAnalysis analysis={view.chart_analysis} caseId={item.id} fileBase={fileBase} readOnly />}
      {tab === '분석 결과' && <AnalysisResultTab item={item} view={view} active={analysisSection} onChange={setAnalysisSection} selectedTimeline={selectedTimeline} selectedNode={selectedNode} onSelectNode={setSelectedNode} onTimeline={goTimeline} fileBase={fileBase} readOnly />}
      {tab === '사건 공유' && <ShareTab readOnly />}
      {tab === COMMUNITY_TAB && <Bang key={token} token={token} />}
    </main>
  </>
}
