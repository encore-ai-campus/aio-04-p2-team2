import { useEffect, useState } from 'react'
import CompareNote, { AGAIN, NOT_YET, Judge, strike, RunButton } from './CompareNote.jsx'
import CarLoader from '../../../components/CarLoader.jsx'

// [과실비율 추정] 화면 (분석 담당 파일).
// 기본 비율은 기준표 표(ratio_table.py)에서 프로그램이 옮긴다. AI 추정 숫자(A4)는 그 옆에 나란히 두어 대조한다(2026-12-10 대표님 결정).
// 추정 비율 줄은 기본 비율 ± 사람이 확인한 수정요소로 프로그램이 계산한다. 공유 화면은 dataBase=/api/shared/{token}로 읽기만 한다.
const ratioText = r => r ? (r.gap != null ? `갑 ${r.gap} : 을 ${r.eul}` : `A ${r.a} : B ${r.b}`) : '-'
const Badge = ({ t, kind = '' }) => <span className={'badge' + (kind ? ' ' + kind : '')}>{t}</span>

export default function RatioTab({ caseId, dataBase = `/api/cases/${caseId}`, readOnly = false }) {
  const [data, setData] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    fetch(`${dataBase}/analysis/ratio`).then(async response => {
      const result = await response.json()
      if (!response.ok) throw new Error(typeof result.detail === 'string' ? result.detail : '불러오지 못했습니다.')
      setData(result)
    }).catch(e => setError(e.message))
  }, [dataBase])

  const send = async (path, method, body) => {
    setBusy(true); setError('')
    try {
      const response = await fetch(`/api/cases/${caseId}/analysis/ratio${path}`, { method, headers: body ? { 'Content-Type': 'application/json' } : {}, body: body ? JSON.stringify(body) : undefined })
      const result = await response.json()
      if (!response.ok) throw new Error(typeof result.detail === 'string' ? result.detail : '처리하지 못했습니다.')
      setData(result)
    } catch (e) { setError(e.message) } finally { setBusy(false) }
  }

  if (!data) return <section className="card"><h2>과실비율 추정</h2>{error ? <p role="alert" className="warn">{error}</p> : <CarLoader label="과실비율 추정을 불러오는 중" />}</section>
  const ai = data.ai_draft
  const base = data.our_side ? { gap: data.gap, eul: data.eul } : { a: data.a, b: data.b }
  const program = ai?.check && (data.our_side
    ? { gap: data.our_side === 'A' ? ai.check.program_a : ai.check.program_b, eul: data.our_side === 'A' ? ai.check.program_b : ai.check.program_a }
    : { a: ai.check.program_a, b: ai.check.program_b })
  return <section className="card" aria-label="과실비율 추정">
    <div className="row"><h2>과실비율 추정</h2><Badge t="참고 추정 · 확정 아님" /></div>
    <p className="fixed" role="note">{data.notice}</p>
    {error && <p role="alert" className="warn">{error}</p>}
    {data.status !== '기본 비율' ? <p>{data.message}{data.chart_no && ` (선택한 유형: ${data.chart_no})`}</p> : <>
      <table><tbody>
        <tr><th>도표</th><td><span className="fixed">{data.current_no}</span>{data.current_no !== data.chart_no && <span className="sub"> (앱 유형 번호 {data.chart_no}, 기준표 옛 번호)</span>} {data.title}</td></tr>
        <tr><th>근거</th><td>{data.book} {data.page}쪽</td></tr>
        <tr><th>A</th><td>{data.a_role}</td></tr>
        <tr><th>B</th><td>{data.b_role}</td></tr>
      </tbody></table>

      <h3>갑은 어느 쪽인가요?</h3>
      <p className="sub">{readOnly ? (data.our_side ? `사건 담당자가 갑 = ${data.our_side}로 골랐습니다.` : '사건 담당자가 아직 고르지 않았습니다.') : '사건 자료를 보고 사람이 고릅니다. 고르면 갑·을 비율로 바꿔 보여 주고, 사고 경위 맵 가운데 사고 그림의 갑·을 표시도 따라 바뀝니다.'}</p>
      {!readOnly && <p>
        <button className="pick cmbtn" disabled={busy} aria-pressed={data.our_side === 'A'} onClick={() => send('/side', 'PUT', { side: 'A' })}>갑 = A ({data.a_role})</button>{' '}
        <button className="pick cmbtn" disabled={busy} aria-pressed={data.our_side === 'B'} onClick={() => send('/side', 'PUT', { side: 'B' })}>갑 = B ({data.b_role})</button>
      </p>}

      <h3>기준표 숫자와 AI 숫자</h3>
      {!readOnly && !ai && <p className="sub">{NOT_YET}</p>}
      {ai && <CompareNote compare={ai.compare} />}
      {ai?.stale && <p className="warn" role="status">사고 경위·자료·사고 유형이 바뀌었습니다. <RunButton label="다시 만들기" /> 를 눌러 주세요.</p>}
      {ai && <p className="sub">{ai.note}</p>}
      <table><thead><tr><th>구분</th><th className="n">비율</th><th>상태</th></tr></thead><tbody>
        <tr><td>기준표 기본 비율 ({data.current_no})</td><td className="n fixed">{ratioText(base)}</td><td><Badge t="기준표" kind="conf" /></td></tr>
        <tr><td>AI 추정 비율</td><td className="n">{ai?.ai ? ratioText(ai.ai) : (ai ? '없음' : '아직 만들지 않음')}</td><td>{ai?.ai ? <Badge t="AI · 미확정" /> : <Badge t="미작성" />}</td></tr>
        {program && <tr><td>AI 계산 검사: 기본 비율 ± AI 수정요소</td><td className="n">{ratioText(program)}</td>
          <td><Badge t={ai.check.same ? 'AI 숫자와 같음' : 'AI 숫자와 다름'} kind={ai.check.same ? 'conf' : 'diff'} /></td></tr>}
      </tbody></table>
      {ai?.check && !ai.check.same && <p className="warn" role="status">{ai.check.text}</p>}

      <h3>수정요소 후보</h3>
      {ai?.adjustments?.length ? <table><thead><tr><th>차</th><th>수정요소</th><th className="n">가감</th><th>근거 사건 자료 인용</th><th>상태</th></tr></thead><tbody>
        {ai.adjustments.map(row => <tr key={row.id}><td style={strike(row)}>{row.side}</td><td style={strike(row)}>{row.factor}</td><td className="n" style={strike(row)}>{row.delta > 0 ? '+' : ''}{row.delta}</td>
          <td className="sub" style={strike(row)}>{row.source}: “{row.quote}”</td>
          <td><Judge row={row} busy={busy} readOnly={readOnly} onJudge={(id, action) => send(`/${id}/${action}`, 'PUT')} /></td></tr>)}
      </tbody></table> : <p className="sub">{ai ? (ai.method === '없음' ? <>AI 키가 생기면 <RunButton label="다시 만들기" /> 로 수정요소 후보를 찾습니다.</> : '사건 자료 근거가 있는 수정요소 후보가 없습니다.') : <><RunButton label="AI 결과 만들기" /> 를 누르면 AI가 사고 경위에서 근거 문장이 있는 수정요소 후보를 찾습니다.</>}</p>}

      <table><tbody>
        <tr><td>기준표 기본 비율</td><td className="n">{ratioText(base)}</td><td><Badge t="기준표" kind="conf" /></td></tr>
        <tr><td>확인된 수정요소</td><td className="n">{ai?.confirmed ? `${ai.confirmed}건` : '없음'}</td><td><Badge t={ai?.confirmed ? '사용자 확인' : '미작성'} kind={ai?.confirmed ? 'conf' : ''} /></td></tr>
        <tr><td className="fixed">추정 비율 (기본 비율 ± 확인된 수정요소)</td><td className="n fixed">{ratioText(ai ? ai.estimate : base)}</td><td><Badge t="프로그램 계산" kind="conf" /></td></tr>
      </tbody></table>
    </>}
  </section>
}
