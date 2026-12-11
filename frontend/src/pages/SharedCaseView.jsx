import { useEffect, useState } from 'react'
import ChartAnalysis from '../features/cases/ChartAnalysis.jsx'
import AnalysisResultTab from '../features/cases/views/AnalysisResultTab.jsx'
import CaseInfoTab from '../features/cases/views/CaseInfoTab.jsx'
import DashboardTab from '../features/cases/views/DashboardTab.jsx'
import Bang, { COMMUNITY_TAB } from '../components/Bang.jsx'
import CaseHeader from '../features/cases/views/CaseHeader.jsx'
import { CASE_TABS } from '../features/cases/views/tabs.js'
import CarLoader from '../components/CarLoader.jsx'
import { SessionBar } from '../features/session/SessionBar.jsx'

const LOAD_ERROR = '공유 사건을 불러오지 못했습니다.'

function SharedCaseError({ invalid, message }) {
  return <>
    <SessionBar />
    <div className="login-shell">
      <main className="status-main shared-error-main">
        <div className="status-card shared-error-card" role="alert">
          <svg className="shared-error-icon" viewBox="0 0 48 48" aria-hidden="true" focusable="false">
            <path d="M21.4 8.5a3 3 0 0 1 5.2 0l16.1 27.9a3 3 0 0 1-2.6 4.6H7.9a3 3 0 0 1-2.6-4.6z" fill="#fff6e7" stroke="currentColor" strokeWidth="2" />
            <path d="M24 18v9" stroke="currentColor" strokeWidth="2.8" strokeLinecap="round" />
            <circle cx="24" cy="33" r="1.6" fill="currentColor" />
          </svg>
          <div className="shared-error-copy">
            <h1>{message}</h1>
            {invalid ? <p>링크를 보내 주신 분께 문의해 주세요.</p>
              : <button type="button" className="text-button" onClick={() => window.location.reload()}>다시 시도</button>}
          </div>
        </div>
      </main>
    </div>
  </>
}

export default function SharedCaseView({ token }) {
  const [view, setView] = useState(null)
  const [tab, setTab] = useState('대시보드')
  const [analysisSection, setAnalysisSection] = useState('타임밴드')
  const [selectedNode, setSelectedNode] = useState(null)
  const [selectedTimeline, setSelectedTimeline] = useState(null)
  const [error, setError] = useState(null)
  useEffect(() => {
    fetch(`/api/shared/${encodeURIComponent(token)}`).then(async response => {
      if (!response.ok) {
        const invalid = response.status === 404
        const body = await response.json().catch(() => ({}))
        const fallback = invalid ? '공유 링크를 열 수 없습니다' : LOAD_ERROR
        setError({ invalid, message: typeof body.detail === 'string' && body.detail ? body.detail : fallback })
        return
      }
      setView(await response.json())
    }).catch(() => setError({ message: LOAD_ERROR }))
  }, [token])
  if (error) return <SharedCaseError {...error} />
  if (!view) return <CarLoader label="공유 사건을 불러오는 중" />
  const item = view.case
  const fileBase = `/api/shared/${encodeURIComponent(token)}/files`
  const goTimeline = number => { setSelectedTimeline(number); setAnalysisSection('타임밴드') }
  return <>
    <div className="notice">공유받은 사건의 정보와 자료는 읽기 전용입니다. 공유자 소통공간에서는 {view.share_label || '공유자'} 이름으로 글과 댓글을 작성할 수 있으며, 이 링크와 DMA 사용자의 글 및 전체 공개된 글을 볼 수 있습니다.</div>
    <CaseHeader title={item.title} meta={`사고일 ${item.accident_date} · 공유 열람`} badge={<span className="badge">읽기 전용</span>}
      bangOpen={tab === COMMUNITY_TAB} onBang={() => setTab(tab === COMMUNITY_TAB ? '대시보드' : COMMUNITY_TAB)} />
    <nav className="tabs" role="tablist" aria-label="공유 사건 탭">{CASE_TABS.map(name => <button key={name} className="tab" role="tab" aria-selected={tab === name} onClick={() => setTab(name)}>{name}</button>)}</nav>
    <main className="created-main">
      {tab === '대시보드' && <DashboardTab item={item} view={view} readOnly />}
      {tab === '사건 정보' && <CaseInfoTab item={item} view={view} fileBase={fileBase} readOnly />}
      {tab === '자료 추천' && <ChartAnalysis analysis={view.chart_analysis} caseId={item.id} fileBase={fileBase} readOnly />}
      {tab === '분석 결과' && <AnalysisResultTab item={item} view={view} active={analysisSection} onChange={setAnalysisSection} selectedTimeline={selectedTimeline} selectedNode={selectedNode} onSelectNode={setSelectedNode} onTimeline={goTimeline} fileBase={fileBase} readOnly />}
      {tab === COMMUNITY_TAB && <Bang key={token} token={token} />}
    </main>
  </>
}
