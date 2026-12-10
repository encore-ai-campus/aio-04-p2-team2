import { useEffect, useState } from 'react'
import CauseMap from '../../../components/CauseMap.jsx'

// [근인맵] 위의 "AI 초안" 칸 (분석 담당 파일).
// AI(키가 없으면 기존 낱말 규칙)가 사고 경위 문장을 시간 단계 4가지로 나눈다. 원인·책임 판단이 아니다.
// [기존 근인맵]과 [AI 초안]을 바꿔 볼 수 있다. 서버 메모리에만 두므로 서버를 다시 켜면 다시 만들어야 한다.
const BRANCHES = ['사고 전', '직접 행위', '충돌', '사고 후 손해']

export default function CausemapAi({ caseId, fileBase, original }) {
  const [data, setData] = useState(null)
  const [show, setShow] = useState('기존')
  const [sel, setSel] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const call = async (url, method = 'GET') => {
    setError('')
    const response = await fetch(url, { method })
    const result = await response.json()
    if (!response.ok) throw new Error(typeof result.detail === 'string' ? result.detail : '요청을 처리하지 못했습니다.')
    return result
  }
  useEffect(() => { call(`/api/cases/${caseId}/analysis`).then(r => setData(r.causemap_ai)).catch(e => setError(e.message)) }, [caseId])

  const draft = async () => {
    setBusy(true)
    try { setData(await call(`/api/cases/${caseId}/analysis/causemap/draft`, 'POST')); setShow('AI'); setSel(null) } catch (e) { setError(e.message) } finally { setBusy(false) }
  }
  const confirm = async id => {
    setBusy(true)
    try { setData(await call(`/api/cases/${caseId}/analysis/causemap/${id}/confirm`, 'PUT')) } catch (e) { setError(e.message) } finally { setBusy(false) }
  }

  const cm = data && {
    branches: BRANCHES, nodes: data.nodes, heads: [], heads_text: '', heads_basis: '방향 정보가 입력되지 않았습니다',
    notice: '사고 경위 문장을 시간 단계로 나눈 것이며 원인이나 책임 판단이 아닙니다.', note: data.note,
  }
  return <>
    <section className="card" aria-label="근인맵 AI 초안">
      <div className="row"><h2>근인맵 AI 초안</h2>{data && <span className="badge">{data.method === 'AI' ? 'AI 초안' : '규칙 기반'} · 확인 {data.confirmed}/{data.total}</span>}</div>
      <p className="sub">사고 경위 문장을 사고 전 · 직접 행위 · 충돌 · 사고 후 손해로 나누고, 확인에 필요한 자료 번호를 붙입니다.</p>
      <p>
        <button className="pick cmbtn" disabled={busy} onClick={draft}>{busy ? '나누는 중…' : data ? '초안 다시 만들기' : 'AI 초안 만들기'}</button>{' '}
        {data && <>
          <button className="pick cmbtn" aria-pressed={show === '기존'} onClick={() => setShow('기존')}>기존 근인맵</button>{' '}
          <button className="pick cmbtn" aria-pressed={show === 'AI'} onClick={() => setShow('AI')}>AI 초안 보기</button>
        </>}
      </p>
      {error && <p role="alert" className="warn">{error}</p>}
      {data && data.dropped > 0 && <p className="sub">원문에 없는 인용, 형식 오류, 판단 낱말 때문에 {data.dropped}건을 버렸습니다.</p>}
      {data && data.stale && <p className="warn" role="status">초안을 만든 뒤 사고 경위나 자료가 바뀌었습니다. [초안 다시 만들기]를 눌러 주세요.</p>}
    </section>
    {show === 'AI' && cm
      ? (cm.nodes.length ? <CauseMap cm={cm} sel={sel} setSel={setSel} ok={{}} setOk={() => {}} onConfirm={confirm} fileBase={fileBase} goTimeline={() => {}} />
        : <section className="card"><p>나눌 문장을 찾지 못했습니다.</p></section>)
      : original}
  </>
}
