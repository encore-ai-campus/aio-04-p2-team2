import { useEffect, useRef, useState } from 'react'
import { NEED_STATEMENT, RUN_EVENT, setStatementSaved } from './CompareNote.jsx'
import { confirmDialog } from '../../../components/ui.jsx'
import { AiOff, useAiStatus } from '../../../components/aiStatus.jsx'
import CarLoader from '../../../components/CarLoader.jsx'

// [분석 결과] 맨 위의 [AI 초안 만들기] 버튼 (분석 담당 파일).
// [타임밴드] → [사고 경위 맵]·사고 그림 → [과실비율 추정]의 도표 후보·AI 추정 초안을 차례로 만든다. 만든 초안은 모두 미확정이고, 각 하부 버튼 화면에서 사람이 확인한다.
export default function DraftAll({ caseId, hasStatement = true, onDone }) {
  const [busy, setBusy] = useState(false)
  const [steps, setSteps] = useState(null)
  const [error, setError] = useState('')
  const ai = useAiStatus()
  const fake = Boolean(ai?.fake)
  const [made, setMade] = useState(false)  // 서버에 이미 만든 결과가 있으면 화면을 새로 열어도 [다시 만들기]
  const [hasPrev, setHasPrev] = useState(false)  // 이전 결과가 있어야 [이전으로]를 누를 수 있다
  const [showingPrevious, setShowingPrevious] = useState(false)
  useEffect(() => { setStatementSaved(hasStatement) }, [hasStatement])
  useEffect(() => {
    fetch(`/api/cases/${caseId}/analysis`).then(r => r.json())
      .then(r => {
        setMade(!!(r.timeband_ai || r.causemap_ai || r.scene?.draft || r.ratio?.ai_draft))
        setHasPrev(!!(r.timeband_ai?.compare || r.causemap_ai?.compare || r.scene?.draft?.compare || r.ratio?.ai_draft?.compare))
        setShowingPrevious(Boolean(r.showing_previous))
        if (r.last_run) setSteps(r.last_run)  // 탭을 옮겼다 돌아와도 마지막 진행 보고를 보여 준다
      }).catch(() => {})
  }, [caseId])

  const card = useRef(null)
  const runRef = useRef(null)
  const sending = useRef(false)
  const [operation, setOperation] = useState(null)
  // path: draft-all([다시 만들기]) 또는 restore-previous([이전으로], 바로 앞 결과로 되돌림. AI를 부르지 않는다)
  const send = async path => {
    if (sending.current) return
    sending.current = true
    setError('')
    try {
      if (!await confirmDialog({
        title: path === 'draft-all' ? (made ? 'AI 결과를 다시 만들까요?' : 'AI 결과를 만들까요?') : showingPrevious ? '새 결과를 다시 볼까요?' : '이전 결과를 볼까요?',
        body: `결과가 바뀌면 기존에 [자료와 일치/불일치]로 판정한 줄의 판정이 풀릴 수 있습니다. 확인할 판정이 없다면 풀릴 판정도 없습니다. ${path === 'draft-all' ? '[이전 결과 보기]로 돌아갈 수 있습니다.' : showingPrevious ? '방금 전의 새 결과를 다시 표시합니다.' : '직전 결과를 표시합니다. 한 번 더 누르면 새 결과로 돌아갑니다.'}`,
        action: path === 'draft-all' ? (made ? '다시 만들기' : '만들기') : showingPrevious ? '새 결과 보기' : '이전 결과 보기' })) return
      setBusy(true); setOperation(path)
      const response = await fetch(`/api/cases/${caseId}/analysis/${path}`, { method: 'POST' })
      const result = await response.json()
      if (!response.ok) throw new Error(typeof result.detail === 'string' ? result.detail : '처리하지 못했습니다.')
      setSteps(result.steps)
      setMade(true)
      setHasPrev(result.steps.some(step => step.compare))
      setShowingPrevious(Boolean(result.showing_previous))
      await onDone?.()
    } catch (e) { setError(e.message) } finally { sending.current = false; setBusy(false); setOperation(null) }
  }

  const aiReady = useRef(false)
  aiReady.current = Boolean(ai?.ready) && hasStatement
  runRef.current = () => { card.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }); if (!busy && aiReady.current) send('draft-all') }
  // 각 칸 안의 [AI 결과 만들기]·[다시 만들기] 버튼(CompareNote의 RunButton)이 보내는 신호를 받는다
  useEffect(() => {
    const run = () => runRef.current()
    window.addEventListener(RUN_EVENT, run)
    return () => window.removeEventListener(RUN_EVENT, run)
  }, [])

  return <section ref={card} className="card" aria-label="AI 결과 만들기">
    {busy && <CarLoader label={operation === 'restore-previous' ? (showingPrevious ? '새 분석 결과로 전환하는 중' : '이전 분석 결과로 전환하는 중') : 'AI 분석 결과를 만드는 중'} />}
    <div className="card-head"><h2>AI 결과 만들기</h2><span className="card-actions">
      {(steps || made) && hasPrev && <button type="button" className={`analysis-history-button${showingPrevious ? ' forward' : ''}`} disabled={busy} title={showingPrevious ? '방금 전의 새 결과를 다시 표시합니다' : '직전 결과를 표시합니다. 한 번 더 누르면 새 결과로 돌아갑니다'} onClick={() => send('restore-previous')}>{showingPrevious ? '새 결과 다시 보기' : '이전 결과 보기'}</button>}
      <button className={steps || made ? 'analysis-run-button rerun analysis-main-run' : 'solid-button'} disabled={busy || !ai?.ready || !hasStatement} onClick={() => send('draft-all')}>{busy ? '처리 중…' : steps || made ? 'AI 결과 다시 만들기' : 'AI 결과 만들기'}</button>
    </span></div>
    <p className="sub">타임밴드 → 사고 경위 맵 → 도표 후보 → 과실비율 순서로 만듭니다. 미확정 결과이니 화면마다 확인해 주세요. 자료가 바뀌면 [AI 결과 다시 만들기]를 누르세요.</p>
    <AiOff status={ai} />
    {ai?.ready && !hasStatement && <p className="need-hint" role="note">{NEED_STATEMENT}</p>}
    {ai?.ready && <p className="sub send-notice" role="note">[AI 결과 만들기]를 누르면 저장된 사건 정보와 자료(개인정보 포함)가 분석을 위해 OpenAI로 전송됩니다.</p>}
    {fake && <p className="warn" role="note"><b>가짜 AI 모드</b>: 가상 사건 4건에 미리 써 둔 답으로 시험 중입니다.</p>}
    {error && <p role="alert" className="warn">{error}</p>}
    {steps && <ul>{steps.map(step => <li key={step.key}>
      <span className="fixed">{step.name}</span> <span className={'badge' + (step.status === '완료' || step.status === '되돌림' ? ' conf' : step.status === '실패' ? ' diff' : '')}>{step.status}</span> <span className="sub">{step.message}</span>
    </li>)}</ul>}
    {steps && (() => {  // 판정이 풀린 줄 안내
      const lost = steps.filter(step => step.unjudged > 0)
      if (!lost.length) return <p className="sub" role="status">풀린 판정 없음</p>
      return <p className="warn" role="status">판정이 풀린 줄 {lost.reduce((sum, step) => sum + step.unjudged, 0)}개({lost.map(step => `${step.name} ${step.unjudged}`).join(', ')}) · 바뀐 글 옆의 이전 글을 보고 다시 판정해 주세요.</p>
    })()}
  </section>
}
