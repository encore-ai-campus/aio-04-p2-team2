import { useEffect, useRef, useState } from 'react'
import CompareNote, { AGAIN, NOT_YET, Judge, strike, RunButton } from './CompareNote.jsx'

// [타임밴드] 한 표 (분석 담당 파일).
// 위: 입력값(사고일·사고 시각, 수리 견적일). 아래로 섞여서: AI(키가 없으면 규칙 기반)가 사고 경위와
// TXT·PDF 자료에서 찾은 날짜·시각. [사건 자료와 맞음]으로 확인한 시점만 하단 타임라인 띠와 공유 화면에 올라간다.
// 결과와 확인 기록은 DB에 저장된다.
// 날짜 → 시각 순. 시각을 모르는 사고일은 그날 맨 앞, 시각이 없는 자료 시점은 그날 맨 뒤(서버 build_timeline과 같은 규칙)
const order = row => [row.certainty === '추정 시점' ? 1 : 0, row.when, row.clock || (row.id === 'accident' ? '' : '99:99'), row.input ? 0 : 1].join('|')

function Rows({ rows, busy, onJudge, selectedKey }) {
  return <table className="timeband-table"><thead><tr><th>일자</th><th>시각</th><th>내용</th><th>출처 · 근거</th><th>상태</th></tr></thead><tbody>
    {rows.map(row => <tr key={row.id} className={row.id === selectedKey ? 'sel' : ''}>
      <td style={strike(row)}>{row.when}</td><td style={strike(row)}>{row.clock || (row.input ? '미입력' : '미기재')}</td><td style={strike(row)}>{row.title}</td>
      <td style={strike(row)}><span className="fixed">{row.doc}</span>{row.quote && <><br /><span className="sub">“{row.quote}”</span></>}</td>
      <td>{row.input ? (row.doc === '견적서 확인값' ? <span className="badge conf">견적 확인 완료</span> : <span className="badge">입력값</span>) : <Judge row={row} busy={busy} onJudge={onJudge} />}</td>
    </tr>)}
  </tbody></table>
}

export default function TimebandAi({ caseId, inputRows = [], selectedKey, onChanged }) {
  const sectionRef = useRef(null)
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
  useEffect(() => {
    if (selectedKey) sectionRef.current?.querySelector('tr.sel')?.scrollIntoView({ behavior: 'smooth', block: 'center' })
  }, [selectedKey, data])

  const judge = async (id, action = 'confirm') => {
    setBusy(true)
    try {
      setData(await call(`/api/cases/${caseId}/analysis/timeband/${id}/${action}`, 'PUT'))
      onChanged?.()  // 하단 타임라인 띠에 확인한 시점을 반영한다
    } catch (e) { setError(e.message) } finally { setBusy(false) }
  }

  const inputs = inputRows.map(row => ({ id: row.key, input: true, when: row.when, clock: row.clock, title: row.title, doc: row.source }))
  const found = data ? data.events : []
  const dated = [...inputs, ...found.filter(row => row.certainty !== '추정 시점')].sort((a, b) => order(a).localeCompare(order(b)))
  const guessed = found.filter(row => row.certainty === '추정 시점')
  return <section ref={sectionRef} className="card" aria-label="타임밴드">
    <div className="row"><h2>타임밴드</h2>{data && <span className="badge">{data.method === 'AI' ? 'AI 결과' : '규칙 기반'} · {data.total ? `확인 ${data.confirmed}/${data.total}` : '찾은 문장 0건'}</span>}</div>
    <p className="sub">입력한 날짜·시각과, 사고 경위·TXT·PDF 자료에서 찾은 시점입니다. [자료와 일치]로 확인한 시점만 아래 타임라인에 올라갑니다.</p>
    {error && <p role="alert" className="warn">{error}</p>}
    {!data && !error && <p className="sub">{NOT_YET}</p>}
    {data && <>
      {data.note && <p className="sub">{data.note}</p>}
      {!data.total && <p className="sub">날짜가 적힌 견적서·진술서 파일을 올린 뒤 <RunButton label="AI 결과 다시 만들기" />를 누르면 찾습니다.</p>}
      <CompareNote compare={data.compare} />
      {data.stale && <p className="analysis-refresh" role="status">{AGAIN}</p>}
    </>}
    <Rows rows={dated} busy={busy} onJudge={judge} selectedKey={selectedKey} />
    {guessed.length > 0 && <><h3>추정 시점</h3><p className="sub">자료에 날짜가 적혀 있지 않아 순서를 정할 수 없는 항목입니다.</p><Rows rows={guessed} busy={busy} onJudge={judge} selectedKey={selectedKey} /></>}
  </section>
}
