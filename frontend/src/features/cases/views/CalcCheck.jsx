import { useEffect, useState } from 'react'
import { won } from './format.js'

// [계산표·추정 손해액] 아래 "사건 자료 대조"와 "추정 손해액" 칸 (분석 담당 파일). AI를 쓰지 않는다.
// 견적 항목 뽑기는 [자료 추천]의 "AI로 읽기"와 사람 확인이 하고, 여기서는 확인된 값이 사건 자료 글에 있는지만 본다.
const stateBadge = state => <span className={'badge' + (state === '사건 자료에 있음' || state === '프로그램 계산' ? ' conf' : state === '사건 자료에서 못 찾음' ? ' diff' : '')}>{state}</span>

export default function CalcCheck({ caseId }) {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => {
    fetch(`/api/cases/${caseId}/analysis`).then(async response => {
      const result = await response.json()
      if (!response.ok) throw new Error(typeof result.detail === 'string' ? result.detail : '불러오지 못했습니다.')
      setData(result.calc_check)
    }).catch(e => setError(e.message))
  }, [caseId])

  if (error) return <section className="card"><p role="alert" className="warn">{error}</p></section>
  if (!data) return null
  const { check, damage } = data
  return <>
    {check && <section className="card" aria-label="사건 자료 대조">
      <div className="row"><h2>사건 자료 대조</h2><span className="badge">프로그램 대조 · {check.found}/{check.total}</span></div>
      <p className="sub">{check.note}</p>
      <table><thead><tr><th>항목</th><th className="n">금액</th><th>사건 자료 대조</th></tr></thead><tbody>
        {check.items.map((row, index) => <tr key={index}><td>{row.name}</td><td className="n">{won(row.amount)}</td><td>{stateBadge(row.state)}</td></tr>)}
        <tr><td>견적서 합계란</td><td className="n">{check.doc_total == null ? '입력 전' : won(check.doc_total)}</td><td>{stateBadge(check.doc_total_state)}</td></tr>
      </tbody></table>
    </section>}
    <section className="card" aria-label="추정 손해액">
      <h2>추정 손해액</h2>
      <p className="fixed" role="note">{damage.notice}</p>
      <table><thead><tr><th>항목</th><th className="n">금액</th><th>근거</th><th>상태</th></tr></thead><tbody>
        {damage.rows.map(row => <tr key={row.name}><td>{row.name}</td><td className="n">{row.amount == null ? '-' : won(row.amount)}</td><td className="sub">{row.basis}</td><td>{stateBadge(row.state)}</td></tr>)}
        <tr><td className="fixed">합계</td><td className="n fixed">{damage.sum == null ? '-' : won(damage.sum)}</td><td className="sub">프로그램 계산</td><td /></tr>
      </tbody></table>
    </section>
  </>
}
