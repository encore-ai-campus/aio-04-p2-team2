import { useEffect, useRef, useState } from 'react'
import { RUN_EVENT } from './CompareNote.jsx'

// [분석 결과] 맨 위의 [AI 초안 만들기] 버튼 (분석 담당 파일).
// [타임밴드] → [사고 경위 맵]·사고 그림 → [과실비율 추정]의 도표 후보·AI 추정 초안을 차례로 만든다. 만든 초안은 모두 미확정이고, 각 하부 버튼 화면에서 사람이 확인한다.
export default function DraftAll({ caseId, onDone }) {
  const [busy, setBusy] = useState(false)
  const [steps, setSteps] = useState(null)
  const [error, setError] = useState('')
  const [fake, setFake] = useState(false)
  const [made, setMade] = useState(false)  // 서버에 이미 만든 결과가 있으면 화면을 새로 열어도 [다시 만들기]
  const [hasPrev, setHasPrev] = useState(false)  // 이전 결과가 있어야 [이전으로]를 누를 수 있다
  useEffect(() => { fetch('/api/analysis/mode').then(r => r.json()).then(r => setFake(!!r.fake_ai)).catch(() => {}) }, [])
  useEffect(() => {
    fetch(`/api/cases/${caseId}/analysis`).then(r => r.json())
      .then(r => {
        setMade(!!(r.timeband_ai || r.causemap_ai || r.scene?.draft || r.ratio?.ai_draft))
        setHasPrev(!!(r.timeband_ai?.compare || r.causemap_ai?.compare || r.scene?.draft?.compare || r.ratio?.ai_draft?.compare))
        if (r.last_run) setSteps(r.last_run)  // 탭을 옮겼다 돌아와도 마지막 진행 보고를 보여 준다
      }).catch(() => {})
  }, [caseId])

  const card = useRef(null)
  const runRef = useRef(null)
  // path: draft-all([다시 만들기]) 또는 restore-previous([이전으로], 바로 앞 결과로 되돌림. AI를 부르지 않는다)
  const send = async path => {
    setBusy(true); setError('')
    try {
      const response = await fetch(`/api/cases/${caseId}/analysis/${path}`, { method: 'POST' })
      const result = await response.json()
      if (!response.ok) throw new Error(typeof result.detail === 'string' ? result.detail : '처리하지 못했습니다.')
      setSteps(result.steps)
      setMade(true)
      setHasPrev(result.steps.some(step => step.compare))
      onDone()
    } catch (e) { setError(e.message) } finally { setBusy(false) }
  }

  runRef.current = () => { card.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }); if (!busy) send('draft-all') }
  // 각 칸 안의 [AI 결과 만들기]·[다시 만들기] 버튼(CompareNote의 RunButton)이 보내는 신호를 받는다
  useEffect(() => {
    const run = () => runRef.current()
    window.addEventListener(RUN_EVENT, run)
    return () => window.removeEventListener(RUN_EVENT, run)
  }, [])

  return <section ref={card} className="card" aria-label="AI 결과 만들기">
    <div className="card-head"><h2>AI 결과 만들기</h2><span className="card-actions">
      {(steps || made) && <><button className="btn-quiet" disabled={busy || !hasPrev} title={hasPrev ? '다섯 칸을 바로 앞 결과로 되돌립니다' : '이전 결과가 없습니다'} onClick={() => send('restore-previous')}>이전으로</button>{' '}</>}
      <button className={steps || made ? 'cmbtn' : 'solid-button'} disabled={busy} onClick={() => send('draft-all')}>{busy ? '처리 중…' : steps || made ? '다시 만들기' : 'AI 결과 만들기'}</button>
    </span></div>
    <p className="sub">[타임밴드] → [사고 경위 맵]·사고 그림 → 도표 후보 → [과실비율 추정] 순서로 결과를 만듭니다. 결과는 미확정이며, 각 화면에서 사건 자료와 맞춰 보고 확인해 주세요. 자료가 추가·수정·교체되면 [다시 만들기]를 누르세요. 다섯 결과를 모두 새로 만들고, 칸마다 이전 결과와 같은지 다른지 보여 줍니다. 이미 확인한 줄은 새 결과에 글자 그대로 있으면 확인이 유지됩니다. 다시 만든 결과 대신 바로 앞 결과를 쓰려면 [이전으로]를 누르세요. [계산표·추정 손해액]은 AI 없이 프로그램이 바로 보여 줍니다.</p>
    {fake && <p className="warn" role="note"><b>가짜 AI 모드</b>: 실제 AI가 아니라 가상 사건 4건(가상-001, 가상-002, 가상-003, 교통-01)에 미리 써 둔 답으로 화면을 시험하는 중입니다. 답 뒤의 검사(인용 검증, 금지어, 대조)는 실제와 같이 돕니다.</p>}
    {error && <p role="alert" className="warn">{error}</p>}
    {steps && <ul>{steps.map(step => <li key={step.key}>
      <span className="fixed">{step.name}</span> <span className={'badge' + (step.status === '완료' || step.status === '되돌림' ? ' conf' : step.status === '실패' ? ' diff' : '')}>{step.status}</span> <span className="sub">{step.message}</span>
    </li>)}</ul>}
  </section>
}
