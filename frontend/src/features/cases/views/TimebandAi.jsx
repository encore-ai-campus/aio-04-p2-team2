import { useEffect, useState } from 'react'
import CompareNote, { AGAIN, NOT_YET, Judge, strike, RunButton } from './CompareNote.jsx'

// [타임밴드] 아래의 "자료에서 찾은 시점" 칸 (분석 담당 파일).
// AI(키가 없으면 규칙 기반)가 사고 경위와 TXT·PDF 자료에서 날짜·시각이 적힌 문장을 찾는다.
// 서버 메모리에만 두므로 서버를 다시 켜면 다시 만들어야 한다.
function EventRows({ rows, busy, onConfirm }) {
  return <table><thead><tr><th>일자</th><th>시각</th><th>내용</th><th>출처 · 사건 자료 인용</th><th>상태</th></tr></thead><tbody>
    {rows.map(row => <tr key={row.id}>
      <td style={strike(row)}>{row.when}</td><td style={strike(row)}>{row.clock || '미기재'}</td><td style={strike(row)}>{row.title}</td>
      <td style={strike(row)}><span className="fixed">{row.doc}</span><br /><span className="sub">“{row.quote}”</span></td>
      <td><Judge row={row} busy={busy} onJudge={onConfirm} /></td>
    </tr>)}
  </tbody></table>
}

export default function TimebandAi({ caseId }) {
  const [data, setData] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const call = async (url, method = 'GET') => {
    setError('')
    const response = await fetch(url, { method })
    const result = await response.json()
    if (!response.ok) throw new Error(typeof result.detail === 'string' ? result.detail : '요청을 처리하지 못했습니다.')
    return result
  }
  useEffect(() => { call(`/api/cases/${caseId}/analysis`).then(r => setData(r.timeband_ai)).catch(e => setError(e.message)) }, [caseId])

  const confirm = async (id, action = 'confirm') => {
    setBusy(true)
    try { setData(await call(`/api/cases/${caseId}/analysis/timeband/${id}/${action}`, 'PUT')) } catch (e) { setError(e.message) } finally { setBusy(false) }
  }

  const written = data ? data.events.filter(row => row.certainty === '적힌 날짜') : []
  const guessed = data ? data.events.filter(row => row.certainty !== '적힌 날짜') : []
  return <section className="card" aria-label="자료에서 찾은 시점">
    <div className="row"><h2>자료에서 찾은 시점</h2>{data && <span className="badge">{data.method === 'AI' ? 'AI 결과' : '규칙 기반'} · {data.total ? `확인 ${data.confirmed}/${data.total}` : '찾은 문장 0건'}</span>}</div>
    <p className="sub">사고 경위와 올린 TXT·PDF 자료에서 날짜·시각이 적힌 문장을 찾습니다. 위 표(사용자 입력)는 바뀌지 않습니다.</p>
    {!data && !error && <p className="sub">{NOT_YET}</p>}
    {error && <p role="alert" className="warn">{error}</p>}
    {data && <>
      {data.note && <p className="sub">{data.note}</p>}
      {!data.total && <p className="sub">날짜가 적힌 견적서·진술서 파일을 올린 뒤 <RunButton label="다시 만들기" /> 를 누르면 찾습니다.</p>}
      <CompareNote compare={data.compare} />
      {data.stale && <p className="warn" role="status">{AGAIN}</p>}
      {written.length > 0 && <EventRows rows={written} busy={busy} onConfirm={confirm} />}
      {guessed.length > 0 && <><h3>추정 시점</h3><p className="sub">날짜가 글에 적혀 있지 않아 순서를 확정할 수 없는 항목입니다.</p><EventRows rows={guessed} busy={busy} onConfirm={confirm} /></>}
    </>}
  </section>
}
