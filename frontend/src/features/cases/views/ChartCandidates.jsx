import { useEffect, useState } from 'react'
import CompareNote, { AGAIN, NOT_YET } from './CompareNote.jsx'

// [과실비율 추정] 맨 위 "도표 후보" 칸 (분석 담당 파일). 설계: 팀미팅용_new/DMA_도표후보에이전트_설계_2026-12-10.md
// 도표 후보 에이전트가 세 가지 답(있음 / 준용 / 없음) 중 하나를 낸다. 숫자는 쓰지 않는다.
// 사람이 [이 도표로 확인]을 눌러야 그 도표가 [과실비율 추정]의 기준표 숫자로 쓰인다. 공유 화면은 읽기만 한다.
// 답이 "없음"이면 [과실비율 추정]은 숫자를 보여 주지 않는다. 사람이 [자료 추천] 도표로 확인하면 그 도표를 쓴다.
const RESULT_BADGE = { '있음': ['도표 있음', 'conf'], '준용': ['준용 · 확인 필요', 'diff'], '없음': ['기준표 해당 없음 · 담당자 검토', 'diff'],
  '확인 필요': ['확인 필요', 'diff'], '도표 미선택': ['도표 미선택', ''] }

export default function ChartCandidates({ caseId, dataBase = `/api/cases/${caseId}`, readOnly = false, onChange = () => {} }) {
  const [data, setData] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    fetch(`${dataBase}/analysis/chart`).then(async response => {
      const result = await response.json()
      if (!response.ok) throw new Error(typeof result.detail === 'string' ? result.detail : '불러오지 못했습니다.')
      setData(result)
    }).catch(e => setError(e.message))
  }, [dataBase])

  const send = async (path, method) => {
    setBusy(true); setError('')
    try {
      const response = await fetch(`/api/cases/${caseId}/analysis/chart${path}`, { method })
      const result = await response.json()
      if (!response.ok) throw new Error(typeof result.detail === 'string' ? result.detail : '처리하지 못했습니다.')
      setData(result)
      onChange()
    } catch (e) { setError(e.message) } finally { setBusy(false) }
  }

  if (!data) return error ? <section className="card"><p role="alert" className="warn">{error}</p></section> : null
  const draft = data.draft
  const [label, kind] = draft ? (RESULT_BADGE[draft.result] || [draft.result, '']) : ['아직 만들지 않음', '']
  return <section className="card" aria-label="도표 후보">
    <div className="row"><h2>도표 후보</h2><span className={'badge' + (kind ? ' ' + kind : '')}>{label}</span></div>
    <p className="sub">사고 경위에 맞는 기준표 도표를 고릅니다. 결과: 도표 있음 · 준용(비슷한 도표) · 해당 없음.</p>
    {!readOnly && !draft && <p className="sub">{NOT_YET}</p>}
    {error && <p role="alert" className="warn">{error}</p>}
    <div className="chart-pick-summary"><div className="sub">자료 추천에서 고른 도표: {data.selected || '없음'}<br />계산 도표로 직접 선택: <span className="fixed">{data.pick || '없음'}</span></div>
      {!readOnly && <div className="chart-pick-controls">
        {data.pick && <button type="button" className="chart-pick-clear" disabled={busy} title="취소하면 자료 추천에서 고른 도표를 사용합니다" onClick={() => send('/pick', 'DELETE')}>도표 선택 취소</button>}
        {data.selected && data.pick !== data.selected && (!draft || !draft.candidates.some(c => c.chart === data.selected)) && <button type="button" className="chart-pick-action" disabled={busy} onClick={() => send(`/pick/${encodeURIComponent(data.selected)}`, 'PUT')}>자료 추천 도표로 선택</button>}
      </div>}
    </div>
    {draft && <>
      <CompareNote compare={draft.compare} />
      {draft.stale && <p className="analysis-refresh" role="status">{AGAIN}</p>}
      <p className="sub">{draft.note} (살펴본 도표 {draft.narrowed}건 · {draft.kind})</p>
      {draft.differs_from_selected && <p className="warn" role="status">AI 후보가 [자료 추천]에서 고른 도표({data.selected})와 다릅니다. 확인 필요.</p>}
      {draft.result === '없음' && <p className="fixed" role="note">이유: {draft.reason_kind} · 근거: “{draft.quote}” — 비율 숫자를 만들지 않습니다.</p>}
      {draft.candidates.length > 0 && <table><thead><tr><th>도표</th><th>제목 · 역할</th><th>근거 사건 자료 인용</th><th>고르는 조건</th><th>사건 자료에 있나</th><th>상태</th></tr></thead><tbody>
        {draft.candidates.map(c => <tr key={c.chart}>
          <td><span className="fixed">{c.chart}</span><br /><span className="sub">{c.page}쪽</span></td>
          <td>{c.title}{c.variant && ` — ${c.variant}`}<br /><span className="sub">A {c.a_role} / B {c.b_role}</span>
            {draft.result === '준용' && <><br /><span className="badge diff">준용</span> <span className="sub">다른 점: {c.differs}</span></>}</td>
          <td className="sub">{c.quote ? `사고 경위(입력): “${c.quote}”` : c.by}</td>
          <td>{c.choose || <span className="sub">—</span>}</td>
          <td>{c.in_case ? <span className={'badge' + (c.in_case === '없음' ? ' diff' : '')}>{c.in_case}</span> : <span className="sub">—</span>}</td>
          <td>{data.pick === c.chart ? <span className="badge conf">계산 도표로 선택됨</span> : <span className="badge">미확정</span>}
            {!readOnly && data.pick !== c.chart && <><br /><button type="button" className="chart-pick-action" disabled={busy} onClick={() => send(`/pick/${encodeURIComponent(c.chart)}`, 'PUT')}>계산 도표로 선택</button></>}</td>
        </tr>)}
      </tbody></table>}
      {draft.candidates.length > 1 && <p className="sub">후보끼리 다른 조건만 적었습니다. 사건 자료로 확인되면 도표가 하나로 정해집니다.</p>}
      {draft.candidates.length > 1 && new Set(draft.candidates.map(c => c.quote)).size === 1 && <p className="warn" role="status">후보 {draft.candidates.length}건의 근거가 같습니다. 사건 자료에서 신호 색 같은 고르는 조건을 확인해야 {draft.candidates.length}개 도표 중 하나를 고를 수 있습니다.</p>}
      {draft.result === '준용' && <p className="fixed" role="note">준용은 비슷한 도표를 빌려 쓴 것으로, 확인 전에는 비율을 보여 주지 않습니다.</p>}
    </>}
  </section>
}
