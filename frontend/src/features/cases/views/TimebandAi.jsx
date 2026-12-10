import { useEffect, useState } from 'react'

// [타임밴드] 아래의 "자료에서 찾은 시점" 칸 (분석 담당 파일).
// AI(키가 없으면 규칙 기반)가 사고 경위와 TXT·PDF 자료에서 날짜·시각이 적힌 문장을 찾는다.
// 서버 메모리에만 두므로 서버를 다시 켜면 다시 만들어야 한다.
const stateBadge = state => <span className={'badge' + (state === '사용자 확인' ? ' conf' : '')}>{state}</span>

function EventRows({ rows, busy, onConfirm }) {
  return <table><thead><tr><th>일자</th><th>시각</th><th>내용</th><th>출처 · 원문 인용</th><th>상태</th></tr></thead><tbody>
    {rows.map(row => <tr key={row.id}>
      <td>{row.when}</td><td>{row.clock || '미기재'}</td><td>{row.title}</td>
      <td><span className="fixed">{row.doc}</span><br /><span className="sub">“{row.quote}”</span></td>
      <td>{stateBadge(row.state)}{row.state === '미확정' && onConfirm && <><br /><button className="pick cmbtn" disabled={busy} onClick={() => onConfirm(row.id)}>원문과 맞음</button></>}</td>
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

  const draft = async () => {
    setBusy(true)
    try { setData(await call(`/api/cases/${caseId}/analysis/timeband/draft`, 'POST')) } catch (e) { setError(e.message) } finally { setBusy(false) }
  }
  const confirm = async id => {
    setBusy(true)
    try { setData(await call(`/api/cases/${caseId}/analysis/timeband/${id}/confirm`, 'PUT')) } catch (e) { setError(e.message) } finally { setBusy(false) }
  }

  const written = data ? data.events.filter(row => row.certainty === '적힌 날짜') : []
  const guessed = data ? data.events.filter(row => row.certainty !== '적힌 날짜') : []
  return <section className="card" aria-label="자료에서 찾은 시점">
    <div className="row"><h2>자료에서 찾은 시점</h2>{data && <span className="badge">{data.method === 'AI' ? 'AI 초안' : '규칙 기반'} · 확인 {data.confirmed}/{data.total}</span>}</div>
    <p className="sub">사고 경위와 올린 TXT·PDF 자료에서 날짜·시각이 적힌 문장을 찾습니다. 위 표(사용자 입력)는 바뀌지 않습니다. 사진·스캔본은 읽지 않습니다.</p>
    <p><button className="pick cmbtn" disabled={busy} onClick={draft}>{busy ? '찾는 중…' : data ? '초안 다시 만들기' : 'AI 초안 만들기'}</button></p>
    {error && <p role="alert" className="warn">{error}</p>}
    {data && <>
      {data.note && <p className="sub">{data.note}</p>}
      {data.made_at && <p className="sub" role="status">초안을 만든 시각 {data.made_at}. 자료가 같으면 다시 만들어도 같은 초안이 나옵니다.</p>}
      {data.stale && <p className="warn" role="status">초안을 만든 뒤 사고 경위나 자료가 바뀌었습니다. [초안 다시 만들기]를 눌러 주세요.</p>}
      {written.length > 0 && <EventRows rows={written} busy={busy} onConfirm={confirm} />}
      {guessed.length > 0 && <><h3>추정 시점</h3><p className="sub">날짜가 글에 적혀 있지 않아 순서를 확정할 수 없는 항목입니다.</p><EventRows rows={guessed} busy={busy} onConfirm={confirm} /></>}
    </>}
  </section>
}
