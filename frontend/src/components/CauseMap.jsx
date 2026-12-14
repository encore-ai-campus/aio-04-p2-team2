import { FoldIcon, MinusIcon, PlusIcon, ResetIcon } from './ui.jsx'
import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import SceneDisc from './SceneDisc.jsx'

const W = 1000, H = 640, C = [500, 320], BW = 190, BH = 72
const spread = (n, k, gap) => (k - (n - 1) / 2) * gap

// 가지 위치: 사고 전(왼쪽) / 사고 직전(위) / 충돌(오른쪽) / 사고 후(아래). 노드는 시간순으로 놓는다.
// 가지의 위치·크기는 중요도와 관계가 없다.
const layout = (branch, n) => {
  const ks = Array.from({ length: n }, (_, k) => k)
  if (branch === '사고 전') return { chip: [330, 320], pos: ks.map(k => [140, 320 + spread(n, k, 90)]) }
  if (branch === '사고 직전') return { chip: [500, 190], pos: ks.map(k => [500 + spread(n, k, 250), 110]) }
  if (branch === '충돌') return { chip: [670, 320], pos: ks.map(k => [860, 320 + spread(n, k, 90)]) }
  return { chip: [500, 450], pos: ks.map(k => [500 + spread(n, k, 250), 530]) }
}

// 가운데 그림: 갑·을 차의 머리 방향(진북에서 시계 방향). 값은 사건 자료(서버)가 주며, 진술서 01에 적힌 방향을 각도로 옮긴 것이다. 각도 변환은 시연 가정이다.
const Compass = ({ c, HEAD }) => (
  <g transform={`translate(${c[0]} ${c[1]}) scale(0.95) translate(-500 -350)`}>
    <circle cx="500" cy="350" r="105" fill="#06236B" />
    <circle cx="500" cy="350" r="92" fill="none" stroke="#C9DBF5" strokeWidth="1" strokeDasharray="3 4" />
    <polygon points="500,232 492,248 508,248" fill="#fff" />
    <text x="500" y="266" textAnchor="middle" fontSize="11" fill="#C9DBF5">진북</text>
    <text x="578" y="354" fontSize="11" fill="#C9DBF5" textAnchor="end">90°</text>
    <text x="422" y="354" fontSize="11" fill="#C9DBF5">270°</text>
    <text x="500" y="445" textAnchor="middle" fontSize="14" fontWeight="700" fill="#fff">사고(충돌)</text>
    {!HEAD.length && <text x="500" y="418" textAnchor="middle" fontSize="12" fontWeight="700" fill="#FDE68A">차량 진행 방위 미확인</text>}
    {HEAD.map(h => <g key={h.n}>
      <line x1={h.x} y1={h.y} x2={h.x} y2={h.y - 52} stroke="#C9DBF5" strokeWidth="1.2" strokeDasharray="2 3" />
      <g transform={`translate(${h.x} ${h.y}) rotate(${h.a})`}>
        <rect x="-9" y="-18" width="18" height="36" rx="4" fill="#fff" stroke="#111827" strokeWidth="1.5" />
        <line x1="0" y1="-18" x2="0" y2="-46" stroke="#fff" strokeWidth="3" />
        <polygon points="0,-54 -7,-42 7,-42" fill="#fff" /></g>
      <text x={h.lx} y={h.ly} textAnchor="middle" fontSize="13" fontWeight="700" fill="#fff"
        stroke="#06236B" strokeWidth="3" paintOrder="stroke">{h.n} {h.a}°</text></g>)}
  </g>
)

const shownState = (n, ok) => (n.state === '미확정' && ok[n.id] ? '확정' : n.state)
const stClass = s => ({ '확정': 'conf', '사용자 확인': 'conf', '미제출': 'none', '확인 불가': 'none', '사건 자료와 다름': 'diff' }[s] || '')
const St = ({ t }) => <span className={'badge ' + stClass(t)}>{t}</span>

// actions: AI 결과 화면이 넘겨주는 [사건 자료와 맞음]·[사건 자료와 다름] 버튼.
function NodeDetail({ n, ok, setOk, goTimeline, onConfirm, actions, fileBase, readOnly = false }) {
  const s = shownState(n, ok)
  return (
    <div className="card" style={{ borderStyle: readOnly || s === '확정' ? 'solid' : 'dashed' }}>
      <div className="row"><strong>{n.name || `${n.id} · ${n.branch}`}</strong>{!readOnly && <St t={s} />}</div>
      <p>{n.label}</p>
      <p className="sub">시각: {n.time} · 누가 말했나: {n.said_by}</p>
      {n.sources.length === 0
        ? <p className="sub">출처: {n.none_note}</p>
        : n.sources.map((x, i) => <p className="sub" key={i}>출처: {x.doc} · {x.derived ? '확인한 수치의 요약 · 사건 자료 인용 아님' : x.ok ? <>사건 자료 인용: “{x.quote}”</> : <span className="warn">사건 자료 인용 확인 불가</span>}</p>)}
      {n.evidence.length > 0 && <table><thead><tr><th>증빙 번호</th><th>이름</th><th>상태</th></tr></thead><tbody>
        {n.evidence.map((e, index) => <tr key={`${e.no}-${index}`}><td><strong>{e.no}</strong></td><td>{e.file_id && fileBase ? <a href={`${fileBase}/${e.file_id}`}>{e.name} 다운로드</a> : e.name}</td>
          <td><span className={'badge ' + ({ '있음': 'conf', '없음': 'none' }[e.status] || '')}>{e.status}</span></td></tr>)}</tbody></table>}
      <p className="sub">앞 노드와의 순서(프로그램 검사): {n.order}</p>
      {!actions && (n.tl_no || (!readOnly && ['미확정', '사용자 확인', '확정'].includes(s))) && <div className="map-detail-actions">
        {n.tl_no && <button type="button" className="map-timeline-action" title="타임밴드 탭으로 이동해 해당 시점을 강조합니다" onClick={() => goTimeline(n.tl_no)}>타임밴드에서 이 시점 보기 <span aria-hidden="true">→</span></button>}
        {!actions && !readOnly && s === '미확정' && <button type="button" className="map-confirm-action" onClick={() => onConfirm ? onConfirm(n.id) : setOk({ ...ok, [n.id]: true })}>내용 일치로 확인</button>}
        {!actions && !readOnly && (s === '사용자 확인' || s === '확정') && <button type="button" className="map-unconfirm-action" onClick={() => onConfirm ? onConfirm(n.id, 'unconfirm') : setOk({ ...ok, [n.id]: false })}>내용 확인 취소</button>}
      </div>}
      {actions && !readOnly && <div>{actions(n)}</div>}
    </div>
  )
}

export default function CauseMap({ cm, sel, setSel, ok, setOk, goTimeline, onConfirm, actions, fileBase, readOnly = false }) {
  const [view, setView] = useState('map')
  const [fold, setFold] = useState({})
  const [z, setZ] = useState(1)
  const [z0, setZ0] = useState(1)
  const wrap = useRef(null)
  useEffect(() => {
    const w = wrap.current ? wrap.current.clientWidth : W
    const v = Math.min(1, w / W)
    setZ0(v); setZ(v)
  }, [view])

  // 끌어서 움직이기, 두 손가락이나 휠로 크기 조절. 휠만 굴려도 확대·축소한다. 확대·축소는 가리킨 지점이 제자리에 있도록 한다.
  const zr = useRef(z); zr.current = z
  const pend = useRef(null), ptrs = useRef(new Map()), pinch = useRef(0), moved = useRef(false), dragged = useRef(false)
  const clampZ = v => Math.max(0.3, Math.min(3, +v.toFixed(3)))
  const zoomAt = (f, px, py) => {
    const w = wrap.current; if (!w) return
    const z1 = zr.current, z2 = clampZ(z1 * f)
    pend.current = { u: (w.scrollLeft + px) / z1, v: (w.scrollTop + py) / z1, px, py }
    setZ(z2)
  }
  const zoomBtn = f => { const w = wrap.current; if (w) zoomAt(f, w.clientWidth / 2, w.clientHeight / 2) }
  const reset = () => { pend.current = { u: 0, v: 0, px: 0, py: 0 }; setZ(z0) }
  useLayoutEffect(() => {
    const p = pend.current, w = wrap.current
    if (p && w) { w.scrollLeft = p.u * z - p.px; w.scrollTop = p.v * z - p.py; pend.current = null }
  }, [z])
  useEffect(() => {
    const w = wrap.current; if (!w) return
    const onWheel = e => { e.preventDefault(); const r = w.getBoundingClientRect(); zoomAt(e.deltaY < 0 ? 1.15 : 1 / 1.15, e.clientX - r.left, e.clientY - r.top) }
    w.addEventListener('wheel', onWheel, { passive: false })
    return () => w.removeEventListener('wheel', onWheel)
  }, [view])
  const down = e => { ptrs.current.set(e.pointerId, { x: e.clientX, y: e.clientY, sx: e.clientX, sy: e.clientY }); moved.current = false
    if (ptrs.current.size === 2) { const [a, b] = [...ptrs.current.values()]; pinch.current = Math.hypot(a.x - b.x, a.y - b.y) } }
  const move = e => {
    const p = ptrs.current.get(e.pointerId), w = wrap.current; if (!p || !w) return
    if (ptrs.current.size >= 2) {
      p.x = e.clientX; p.y = e.clientY
      const [a, b] = [...ptrs.current.values()], d = Math.hypot(a.x - b.x, a.y - b.y), r = w.getBoundingClientRect()
      if (pinch.current > 0 && d > 0) { zoomAt(d / pinch.current, (a.x + b.x) / 2 - r.left, (a.y + b.y) / 2 - r.top); moved.current = true }
      pinch.current = d; return
    }
    const dx = e.clientX - p.x, dy = e.clientY - p.y
    if (!moved.current && Math.hypot(e.clientX - p.sx, e.clientY - p.sy) < 6) return
    if (!moved.current) { try { w.setPointerCapture(e.pointerId) } catch (x) { /* 무시 */ } }
    moved.current = true; w.scrollLeft -= dx; w.scrollTop -= dy; p.x = e.clientX; p.y = e.clientY
  }
  const up = e => {
    if (!ptrs.current.delete(e.pointerId)) return
    pinch.current = 0
    if (ptrs.current.size === 0 && moved.current) { dragged.current = true; setTimeout(() => { dragged.current = false }, 0); moved.current = false }
  }
  const noClickAfterDrag = e => { if (dragged.current) { e.stopPropagation(); e.preventDefault(); dragged.current = false } }

  const byBranch = cm.branches.map(b => ({ b, nodes: cm.nodes.filter(n => n.branch === b) }))
  const selNode = cm.nodes.find(n => n.id === sel)
  const lineCls = n => (readOnly || ['확정', '사용자 확인'].includes(shownState(n, ok)) ? '' : ' dash')

  return (
    <section className="card">
      <div className="row"><h2>사고 경위 맵</h2><span>{readOnly ? <span className="badge">조회용</span> : <St t="미확정" />}</span></div>
      <p className="fixed" role="note">{cm.notice}</p>
      <p className="sub">{cm.note} 가지의 위치·크기·색은 중요도나 비중을 뜻하지 않습니다.</p>
      <div className="segmented-row">
        <div className="segmented" role="group" aria-label="사고 경위 맵 보기">
          <button type="button" aria-pressed={view === 'map'} onClick={() => setView('map')}>그림</button>
          <button type="button" aria-pressed={view === 'list'} onClick={() => setView('list')}>목록</button>
        </div>
        {view === 'map' && <span className="card-actions" style={{ marginLeft: 'auto' }}>
          <button type="button" className="icon-btn" aria-label="확대" title="확대" onClick={() => zoomBtn(1.25)}><PlusIcon /></button>
          <button type="button" className="icon-btn" aria-label="축소" title="축소" onClick={() => zoomBtn(1 / 1.25)}><MinusIcon /></button>
          <button type="button" className="icon-btn" aria-label="처음 크기로" title="처음 크기로" onClick={reset}><ResetIcon /></button></span>}
      </div>

      {view === 'map' && <>
        <div className="cmwrap" ref={wrap} onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={up} onClickCapture={noClickAfterDrag}
          aria-label="사고 경위 맵 그림. 끌어서 움직이고, 두 손가락 또는 휠로 크기를 바꿉니다">
          <div style={{ width: W * z, height: H * z }}>
            <div className="cmmap" style={{ width: W, height: H, transform: `scale(${z})` }}>
              <svg width={W} height={H} className="cmsvg" aria-hidden="true">
                {byBranch.map(({ b, nodes }) => { const L = layout(b, nodes.length); return <g key={b}>
                  <line x1={C[0]} y1={C[1]} x2={L.chip[0]} y2={L.chip[1]} className="cmline" />
                  {!fold[b] && nodes.map((n, k) => <line key={n.id} x1={L.chip[0]} y1={L.chip[1]} x2={L.pos[k][0]} y2={L.pos[k][1]}
                    className={'cmline' + lineCls(n) + (n.state === '미제출' ? ' faint' : '')} />)}</g> })}
                {cm.scene?.status === '그림' ? <SceneDisc c={C} scene={cm.scene} /> : <Compass c={C} HEAD={cm.heads || []} />}
              </svg>
              {byBranch.map(({ b, nodes }) => { const L = layout(b, nodes.length); return <div key={b}>
                <button className="cmchip" style={{ left: L.chip[0] - 60, top: L.chip[1] - 16 }} aria-expanded={!fold[b]}
                  onClick={() => setFold({ ...fold, [b]: !fold[b] })}><FoldIcon open={!fold[b]} />{b} {nodes.length}</button>
                {!fold[b] && nodes.map((n, k) => { const s = shownState(n, ok); return (
                  <button key={n.id} className={'cmnode ' + (readOnly ? '' : stClass(s)) + (sel === n.id ? ' sel' : '')} aria-pressed={sel === n.id}
                    style={{ left: L.pos[k][0] - BW / 2, top: L.pos[k][1] - BH / 2, width: BW, height: BH }} onClick={() => setSel(n.id)}>
                    <span className="cmid">{n.name || n.id} {!readOnly && <St t={s} />}</span><span className="cmlabel">{n.label}</span></button>) })}</div> })}
            </div>
          </div>
        </div>
        <p className="sub">{readOnly ? '노드를 누르면 입력 원문과 연결 자료를 볼 수 있습니다.' : '실선은 확인함, 점선은 미확정입니다. 노드를 누르면 출처가 열립니다.'}</p>
        {selNode ? <NodeDetail n={selNode} ok={ok} setOk={setOk} goTimeline={goTimeline} onConfirm={onConfirm} actions={actions} fileBase={fileBase} readOnly={readOnly} /> : null}
      </>}

      {view === 'list' && <>
        <p className="sub">위→아래는 시간 순서이며 원인을 뜻하지 않습니다.</p>
        {byBranch.map(({ b, nodes }) => <div key={b}><h2>{b}</h2>
          {nodes.map(n => <div key={n.id} style={{ marginBottom: 10 }}><NodeDetail n={n} ok={ok} setOk={setOk} goTimeline={goTimeline} onConfirm={onConfirm} actions={actions} fileBase={fileBase} readOnly={readOnly} /></div>)}</div>)}
      </>}
    </section>
  )
}
