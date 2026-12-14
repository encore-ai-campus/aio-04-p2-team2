import { useSyncExternalStore } from 'react'
import { AI_OFF_TEXT, useAiStatus } from '../../../components/aiStatus.jsx'
// [다시 만들기] 뒤 이전 초안과 새 초안 비교 한 줄 (분석 담당 파일). 비교는 서버 프로그램(draft_compare.py)이 한다.
// 같으면 "이전 초안과 같습니다.", 다르면 개수와 달라진 줄을 이전 것과 나란히 보여 준다.
// 칸 안의 버튼: 맨 위 "AI 결과 만들기" 칸의 버튼과 같은 일을 한다(DraftAll이 이 신호를 받아 다섯 결과를 만든다).
export const RUN_EVENT = 'dma-draft-all'
export const NEED_STATEMENT = '[사건 정보]에서 사고 경위를 저장하면 만들 수 있습니다.'
// 사고 경위가 저장됐는지: DraftAll이 알려 주고, 칸 안의 버튼들이 같은 조건으로 켜지고 꺼진다
let statementSaved = true
const listeners = new Set()
export function setStatementSaved(value) {
  if (statementSaved === value) return
  statementSaved = value
  listeners.forEach(listener => listener())
}
const useStatementSaved = () => useSyncExternalStore(listener => { listeners.add(listener); return () => listeners.delete(listener) }, () => statementSaved)
export function RunButton({ label }) {
  const ai = useAiStatus()
  const hasStatement = useStatementSaved()
  const hint = ai && !ai.ready ? AI_OFF_TEXT : !hasStatement ? NEED_STATEMENT : undefined
  return <button type="button" className={`analysis-run-button${label.includes('다시') ? ' rerun' : ''}`} disabled={!ai?.ready || !hasStatement} title={hint} onClick={() => window.dispatchEvent(new Event(RUN_EVENT))}>{label}</button>
}
// 칸 안의 안내 줄. 사고 경위가 없으면 버튼 대신 무엇을 하면 되는지 보여 준다.
function RunLine({ again }) {
  const hasStatement = useStatementSaved()
  if (!hasStatement) return <span className="need-hint">{NEED_STATEMENT}</span>
  return again ? <><strong>자료가 변경되었습니다.</strong><span>최신 자료를 반영하려면 결과를 다시 만드세요.</span><RunButton label="AI 결과 다시 만들기" /></>
    : <>아직 결과가 없습니다. <RunButton label="AI 결과 만들기" /></>
}
export const AGAIN = <RunLine again />
export const NOT_YET = <RunLine />

export default function CompareNote({ compare }) {
  if (!compare) return null
  if (compare.same) return <p className="sub" role="status"><span className="badge conf">이전 결과와 같음</span> {compare.text}</p>
  return <div role="status">
    <p className="warn"><span className="badge diff">이전 결과와 다름</span> {compare.text}</p>
    <table><thead><tr><th>이전 결과에만 있음 (없어짐)</th><th>새 결과에만 있음 (새로 생김)</th></tr></thead><tbody>
      {Array.from({ length: Math.max(compare.removed.length, compare.added.length) }, (_, k) =>
        <tr key={k}><td className="sub">{compare.removed[k] || ''}</td><td>{compare.added[k] || ''}</td></tr>)}
    </tbody></table>
  </div>
}

// AI 결과 한 줄의 상태와 두 버튼: [사건 자료와 맞음] / [사건 자료와 다름]. 누르지 않으면 미확정.
// [다름]을 누른 줄은 줄을 긋고, 다음 단계(예: 추정 비율)에 쓰지 않는다. 눌렀던 것은 다른 버튼으로 바꿀 수 있다.
// 확인했던 줄의 글이 [다시 만들기]로 바뀌면 미확정으로 돌아가고, 이전 글을 함께 보여 준다(서버 draft_compare.mark).
export const REJECTED = '사건 자료와 다름'
export const strike = row => (row.state === REJECTED ? { textDecoration: 'line-through', opacity: 0.6 } : undefined)

// noBadge: 상태 표시를 이미 다른 자리에 보이는 화면(사고 경위 맵 상자)에서는 상태 표시를 빼고 버튼만 둔다.
export function Judge({ row, busy, onJudge, readOnly = false, noBadge = false }) {
  const kind = row.state === '사용자 확인' ? ' conf' : row.state === REJECTED ? ' diff' : ''
  const status = row.state === '사용자 확인' ? '일치 확인' : row.state === REJECTED ? '불일치' : '검토 전'
  return <>
    {!noBadge && <span className={'badge' + kind}>{status}</span>}
    {row.changed && <p className="warn" role="status">이전에 {row.changed.was === REJECTED ? '[자료와 불일치]로 표시한' : '일치로 확인한'} 줄 · 글이 바뀜<br /><span className="sub">이전 글: {row.changed.before}</span></p>}
    {!readOnly && onJudge && <div className="judge-actions" role="group" aria-label="사건 자료와 대조한 결과">
      {row.state !== '사용자 확인' && <button type="button" className="judge-action match" disabled={busy} aria-label="사건 자료와 일치로 표시" onClick={() => onJudge(row.id, 'confirm')}>{row.state === REJECTED ? '일치로 변경' : '자료와 일치'}</button>}
      {row.state !== REJECTED && <button type="button" className="judge-action mismatch" disabled={busy} aria-label="사건 자료와 불일치로 표시" onClick={() => onJudge(row.id, 'reject')}>{row.state === '사용자 확인' ? '불일치로 변경' : '자료와 불일치'}</button>}
    </div>}
  </>
}
