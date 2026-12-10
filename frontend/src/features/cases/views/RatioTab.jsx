import { useEffect, useState } from 'react'

// [과실비율 추정] 화면 (분석 담당 파일). 숫자는 AI가 아니라 기준표 표(ratio_table.py)에서 프로그램이 옮긴다.
// 갑이 기준표의 A·B 중 어느 자리인지는 사람이 고른다. 수정요소는 팀 미팅 뒤 단계.
export default function RatioTab({ caseId, readOnly = false }) {
  const [data, setData] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    fetch(`/api/cases/${caseId}/analysis`).then(async response => {
      const result = await response.json()
      if (!response.ok) throw new Error(typeof result.detail === 'string' ? result.detail : '불러오지 못했습니다.')
      setData(result.ratio)
    }).catch(e => setError(e.message))
  }, [caseId])

  const pick = async side => {
    setBusy(true); setError('')
    try {
      const response = await fetch(`/api/cases/${caseId}/analysis/ratio/side`, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ side }) })
      const result = await response.json()
      if (!response.ok) throw new Error(typeof result.detail === 'string' ? result.detail : '저장하지 못했습니다.')
      setData(result)
    } catch (e) { setError(e.message) } finally { setBusy(false) }
  }

  if (error) return <section className="card"><h2>과실비율 추정</h2><p role="alert" className="warn">{error}</p></section>
  if (!data) return <section className="card"><h2>과실비율 추정</h2><p>불러오는 중…</p></section>
  return <section className="card" aria-label="과실비율 추정">
    <div className="row"><h2>과실비율 추정</h2><span className="badge">기준표 기본 비율 · 확정 아님</span></div>
    <p className="fixed" role="note">{data.notice}</p>
    {data.status !== '기본 비율' ? <p>{data.message}{data.chart_no && ` (선택한 유형: ${data.chart_no})`}</p> : <>
      <table><tbody>
        <tr><th>도표</th><td><span className="fixed">{data.current_no}</span>{data.current_no !== data.chart_no && <span className="sub"> (앱 유형 번호 {data.chart_no}, 기준표 옛 번호)</span>} {data.title}</td></tr>
        <tr><th>근거</th><td>{data.book} {data.page}쪽</td></tr>
        <tr><th>A</th><td>{data.a_role}</td></tr>
        <tr><th>B</th><td>{data.b_role}</td></tr>
        <tr><th>기본 비율</th><td className="fixed">A {data.a} : B {data.b}</td></tr>
      </tbody></table>
      <h3>갑은 어느 쪽인가요?</h3>
      <p className="sub">사건 자료를 보고 사람이 고릅니다. 고르면 갑·을 비율로 바꿔 보여 줍니다.</p>
      {!readOnly && <p>
        <button className="pick cmbtn" disabled={busy} aria-pressed={data.our_side === 'A'} onClick={() => pick('A')}>갑 = A ({data.a_role})</button>{' '}
        <button className="pick cmbtn" disabled={busy} aria-pressed={data.our_side === 'B'} onClick={() => pick('B')}>갑 = B ({data.b_role})</button>
      </p>}
      <h3>수정요소</h3>
      <p className="sub">{data.adjust_note}</p>
      <table><tbody>
        <tr><td>기본 비율</td><td className="n">{data.our_side ? `갑 ${data.gap} : 을 ${data.eul}` : `A ${data.a} : B ${data.b}`}</td><td><span className="badge conf">기준표</span></td></tr>
        <tr><td>확인된 수정요소</td><td className="n">없음</td><td><span className="badge">미작성</span></td></tr>
        <tr><td className="fixed">추정 비율</td><td className="n fixed">{data.our_side ? `갑 ${data.gap} : 을 ${data.eul}` : '갑의 자리를 골라 주세요'}</td><td><span className="badge conf">프로그램 계산</span></td></tr>
      </tbody></table>
    </>}
  </section>
}
