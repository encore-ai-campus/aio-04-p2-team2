import { useEffect, useState } from 'react'

// [분석 결과] 맨 위의 [AI 초안 만들기] 버튼 (분석 담당 파일).
// [타임밴드] → [사고 경위 맵]·사고 그림 → [과실비율 추정]의 도표 후보·AI 추정 초안을 차례로 만든다. 만든 초안은 모두 미확정이고, 각 하부 버튼 화면에서 사람이 확인한다.
export default function DraftAll({ caseId, onDone }) {
  const [busy, setBusy] = useState(false)
  const [steps, setSteps] = useState(null)
  const [error, setError] = useState('')
  const [fake, setFake] = useState(false)
  useEffect(() => { fetch('/api/analysis/mode').then(r => r.json()).then(r => setFake(!!r.fake_ai)).catch(() => {}) }, [])

  const run = async () => {
    setBusy(true); setError('')
    try {
      const response = await fetch(`/api/cases/${caseId}/analysis/draft-all`, { method: 'POST' })
      const result = await response.json()
      if (!response.ok) throw new Error(typeof result.detail === 'string' ? result.detail : '결과를 만들지 못했습니다.')
      setSteps(result.steps)
      onDone()
    } catch (e) { setError(e.message) } finally { setBusy(false) }
  }

  return <section className="card" aria-label="AI 결과 만들기">
    <div className="row"><h2>AI 결과 만들기</h2><button className="pick cmbtn" disabled={busy} onClick={run}>{busy ? '만드는 중…' : steps ? '다시 만들기' : 'AI 결과 만들기'}</button></div>
    <p className="sub">[타임밴드] → [사고 경위 맵]·사고 그림 → 도표 후보 → [과실비율 추정] 순서로 결과를 만듭니다. 결과는 미확정이며, 각 화면에서 원문과 맞춰 보고 확인해 주세요. 자료가 추가·수정·교체되면 [다시 만들기]를 누르세요. 다섯 결과를 모두 새로 만들고, 칸마다 이전 결과와 같은지 다른지 보여 줍니다. 이미 확인한 줄은 새 결과에 글자 그대로 있으면 확인이 유지됩니다. [계산표·추정 손해액]은 AI 없이 프로그램이 바로 보여 줍니다.</p>
    {fake && <p className="warn" role="note"><b>가짜 AI 모드</b>: 실제 AI가 아니라 가상 사건 4건(가상-001, 교통-01, 교통-02, 교통-03)에 미리 써 둔 답으로 화면을 시험하는 중입니다. 답 뒤의 검사(인용 검증, 금지어, 대조)는 실제와 같이 돕니다.</p>}
    {error && <p role="alert" className="warn">{error}</p>}
    {steps && <ul>{steps.map(step => <li key={step.key}>
      <span className="fixed">{step.name}</span> <span className={'badge' + (step.status === '완료' ? ' conf' : step.status === '실패' ? ' diff' : '')}>{step.status}</span> <span className="sub">{step.message}</span>
    </li>)}</ul>}
  </section>
}
