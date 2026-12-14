import { cloneElement, useEffect, useState } from 'react'
import CauseMap from '../../../components/CauseMap.jsx'
import CompareNote, { AGAIN, NOT_YET } from './CompareNote.jsx'

// 입력 기반 맵과 AI 맵을 모두 조회용으로 표시한다. 어느 쪽에서도 판정하지 않는다.
const BRANCHES = ['사고 전', '사고 직전', '충돌', '사고 후']

// 가운데 원반 사고 그림의 근거 칸. 방위·움직임은 사고 경위에서 뽑은 초안(미확정)이고, 도로 모양은 기준표 도표 구도다.
function SceneCard({ scene, readOnly = false }) {
  if (!scene) return null
  const draft = scene.draft
  return <section className="card" aria-label="사고 그림">
    <div className="row"><h2>사고 그림 (원반 가운데)</h2>{draft && <span className="badge">{draft.method === 'AI' ? 'AI 결과' : '규칙 기반'} · 미확정</span>}</div>
    <p className="sub">충돌 직전 경로와 충돌 지점을 맵 가운데에 그립니다. 도로 모양은 기준표 도표를 단순화한 것입니다.</p>
    {scene.status !== '그림' ? <p>{scene.message}</p> : <>
      {!draft && !readOnly && <p className="sub">{NOT_YET}</p>}
      {draft && <CompareNote compare={draft.compare} />}
      {draft?.stale && !readOnly && <p className="analysis-refresh" role="status">{AGAIN}</p>}
      {draft && <p className="sub">{draft.note}</p>}
      <table><thead><tr><th>차</th><th>도표 역할</th><th>방위</th><th>움직임(사고 경위)</th><th>근거 사건 자료 인용</th><th>상태</th></tr></thead><tbody>
        {scene.vehicles.map(v => <tr key={v.role}><td className="fixed">{v.label}</td><td>{v.move}</td>
          <td>{v.basis ? v.basis.heading : '미상'}</td><td>{v.basis ? v.basis.move : '미상'}</td>
          <td className="sub">{v.basis ? `${v.basis.doc}: “${v.basis.quote}”` : '사고 경위에서 찾지 못함 · 도표 구도만 사용'}</td>
          <td><span className="badge">{v.state}</span></td></tr>)}
      </tbody></table>
      {scene.notes.map((note, k) => <p key={k} className="warn" role="status">{note}</p>)}
    </>}
  </section>
}

export default function CausemapAi({ caseId, dataBase = `/api/cases/${caseId}`, original, readOnly = false }) {
  const [data, setData] = useState(null)
  const [scene, setScene] = useState(null)
  const [show, setShow] = useState('기존')
  const [sel, setSel] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => {
    fetch(`${dataBase}/analysis${readOnly ? '/map' : ''}`).then(async response => {
      const result = await response.json()
      if (!response.ok) throw new Error(typeof result.detail === 'string' ? result.detail : '사고 그림을 불러오지 못했습니다.')
      setData(result.causemap_ai)
      setScene(result.scene)
    }).catch(e => setError(e.message))
  }, [dataBase, readOnly])
  const cm = data && {
    branches: BRANCHES,
    nodes: data.nodes.map((n, k) => ({ ...n, name: `${n.branch} ${data.nodes.slice(0, k + 1).filter(m => m.branch === n.branch).length}` })),
    scene, heads: [], heads_text: '', heads_basis: '방향 정보가 입력되지 않았습니다',
    notice: '시간 순서로 나눈 것이며 원인·책임 판단이 아닙니다.', note: data.note,
  }
  return <>
    <section className="card" aria-label="사고 경위 맵 보기">
      <div className="row"><h2>사고 경위 맵 비교</h2>{data && <span className="badge">{data.method === 'AI' ? 'AI 결과' : '규칙 기반'}</span>}</div>
      <p className="sub">두 맵은 사고 내용을 정리해 보는 화면입니다. 도표·과실비율 계산에는 사용되지 않습니다.</p>
      {!data && !error && !readOnly && <p className="sub">{NOT_YET}</p>}
      <div className="segmented" role="group" aria-label="사고 경위 맵 보기">
        <button type="button" aria-pressed={show === '기존'} onClick={() => { setShow('기존'); setSel(null) }}>입력 기반 맵</button>
        <button type="button" aria-pressed={show === 'AI'} onClick={() => { setShow('AI'); setSel(null) }}>AI 맵</button>
      </div>
      {data && <CompareNote compare={data.compare} />}
      {data?.stale && !readOnly && <p className="analysis-refresh" role="status">{AGAIN}</p>}
    </section>
    {error && <p role="alert" className="warn">{error}</p>}
    <SceneCard scene={scene} readOnly={readOnly} />
    {show === 'AI'
      ? (cm?.nodes.length ? <CauseMap cm={cm} sel={sel} setSel={setSel} ok={{}} fileBase={original?.props?.fileBase} goTimeline={() => {}} readOnly />
        : <section className="card"><h2>AI 맵</h2><p>{data ? '표시할 사고 경위가 없습니다.' : 'AI 결과 만들기를 누르면 사고 경위 맵이 표시됩니다.'}</p></section>)
      : (scene && original?.props?.cm ? cloneElement(original, { cm: { ...original.props.cm, scene } }) : original)}
  </>
}
