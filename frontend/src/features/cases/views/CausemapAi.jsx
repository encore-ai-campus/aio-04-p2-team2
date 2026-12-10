import { cloneElement, useEffect, useState } from 'react'
import CauseMap from '../../../components/CauseMap.jsx'

// [사고 경위 맵] 위의 "AI 초안" 칸 (분석 담당 파일).
// AI(키가 없으면 기존 낱말 규칙)가 사고 경위 문장을 시간 단계 4가지로 나눈다. 원인·책임 판단이 아니다.
// [기존 사고 경위 맵]과 [AI 초안]을 바꿔 볼 수 있다. 서버 메모리에만 두므로 서버를 다시 켜면 다시 만들어야 한다.
const BRANCHES = ['사고 전', '직접 행위', '충돌', '사고 후 손해']

// 가운데 원반 사고 그림의 근거 칸. 방위·움직임은 사고 경위에서 뽑은 초안(미확정)이고, 도로 모양은 기준표 도표 구도다.
function SceneCard({ scene, busy, onDraw }) {
  if (!scene) return null
  const draft = scene.draft
  return <section className="card" aria-label="사고 그림">
    <div className="row"><h2>사고 그림 (원반 가운데)</h2>{draft && <span className="badge">{draft.method === 'AI' ? 'AI 초안' : '규칙 기반'} · 미확정</span>}</div>
    <p className="sub">충돌 직전 진행 경로와 충돌 지점을 사고 경위 맵 가운데 원반에 그립니다. 도로 모양과 배치는 기준표 도표 구도를 단순 도형으로 새로 그린 것이고, 방위와 움직임은 사고 경위 글에서 뽑습니다. 사진·영상 근거는 AI 키가 생긴 뒤에 더합니다.</p>
    {scene.status !== '그림' ? <p>{scene.message}</p> : <>
      <p><button className="pick cmbtn" disabled={busy} onClick={onDraw}>{draft ? '방위·움직임 다시 뽑기' : '방위·움직임 뽑기'}</button></p>
      {draft?.stale && <p className="warn" role="status">사고 경위나 자료가 바뀌었습니다. [방위·움직임 다시 뽑기]를 눌러 주세요.</p>}
      {draft && <p className="sub">{draft.note}{draft.dropped > 0 && ` 원문에 없는 인용이나 형식 오류로 ${draft.dropped}건을 버렸습니다.`}</p>}
      <table><thead><tr><th>차</th><th>도표 역할</th><th>방위</th><th>움직임(사고 경위)</th><th>근거 원문 인용</th><th>상태</th></tr></thead><tbody>
        {scene.vehicles.map(v => <tr key={v.role}><td className="fixed">{v.label}</td><td>{v.move}</td>
          <td>{v.basis ? v.basis.heading : '미상'}</td><td>{v.basis ? v.basis.move : '미상'}</td>
          <td className="sub">{v.basis ? `${v.basis.doc}: “${v.basis.quote}”` : '사고 경위에서 찾지 못함 · 도표 구도만 사용'}</td>
          <td><span className="badge">{v.state}</span></td></tr>)}
      </tbody></table>
      {scene.notes.map((note, k) => <p key={k} className="warn" role="status">{note}</p>)}
      <p className="sub">{scene.basis}</p>
    </>}
  </section>
}

export default function CausemapAi({ caseId, fileBase, original }) {
  const [data, setData] = useState(null)
  const [scene, setScene] = useState(null)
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
  useEffect(() => { call(`/api/cases/${caseId}/analysis`).then(r => { setData(r.causemap_ai); setScene(r.scene) }).catch(e => setError(e.message)) }, [caseId])

  const draft = async () => {
    setBusy(true)
    try { setData(await call(`/api/cases/${caseId}/analysis/causemap/draft`, 'POST')); setShow('AI'); setSel(null) } catch (e) { setError(e.message) } finally { setBusy(false) }
  }
  const drawScene = async () => {
    setBusy(true)
    try { setScene(await call(`/api/cases/${caseId}/analysis/scene/draft`, 'POST')) } catch (e) { setError(e.message) } finally { setBusy(false) }
  }
  const confirm = async id => {
    setBusy(true)
    try { setData(await call(`/api/cases/${caseId}/analysis/causemap/${id}/confirm`, 'PUT')) } catch (e) { setError(e.message) } finally { setBusy(false) }
  }

  const cm = data && {
    branches: BRANCHES, nodes: data.nodes, scene, heads: [], heads_text: '', heads_basis: '방향 정보가 입력되지 않았습니다',
    notice: '사고 경위 문장을 시간 단계로 나눈 것이며 원인이나 책임 판단이 아닙니다.', note: data.note,
  }
  return <>
    <section className="card" aria-label="사고 경위 맵 AI 초안">
      <div className="row"><h2>사고 경위 맵 AI 초안</h2>{data && <span className="badge">{data.method === 'AI' ? 'AI 초안' : '규칙 기반'} · 확인 {data.confirmed}/{data.total}</span>}</div>
      <p className="sub">사고 경위 문장을 사고 전 · 직접 행위 · 충돌 · 사고 후 손해로 나누고, 확인에 필요한 자료 번호를 붙입니다.</p>
      <p>
        <button className="pick cmbtn" disabled={busy} onClick={draft}>{busy ? '나누는 중…' : data ? '초안 다시 만들기' : 'AI 초안 만들기'}</button>{' '}
        {data && <>
          <button className="pick cmbtn" aria-pressed={show === '기존'} onClick={() => setShow('기존')}>기존 사고 경위 맵</button>{' '}
          <button className="pick cmbtn" aria-pressed={show === 'AI'} onClick={() => setShow('AI')}>AI 초안 보기</button>
        </>}
      </p>
      {error && <p role="alert" className="warn">{error}</p>}
      {data && data.dropped > 0 && <p className="sub">원문에 없는 인용, 형식 오류, 판단 낱말 때문에 {data.dropped}건을 버렸습니다.</p>}
      {data && data.stale && <p className="warn" role="status">초안을 만든 뒤 사고 경위나 자료가 바뀌었습니다. [초안 다시 만들기]를 눌러 주세요.</p>}
    </section>
    <SceneCard scene={scene} busy={busy} onDraw={drawScene} />
    {show === 'AI' && cm
      ? (cm.nodes.length ? <CauseMap cm={cm} sel={sel} setSel={setSel} ok={{}} setOk={() => {}} onConfirm={confirm} fileBase={fileBase} goTimeline={() => {}} />
        : <section className="card"><p>나눌 문장을 찾지 못했습니다.</p></section>)
      : (scene && original?.props?.cm ? cloneElement(original, { cm: { ...original.props.cm, scene } }) : original)}
  </>
}
