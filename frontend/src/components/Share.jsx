import { Fragment } from 'react'
import { won } from '../features/cases/views/format.js'

const B = ({ t }) => <span className={'badge ' + ({ '확정': 'conf', '있음': 'conf', '불일치': 'diff', '없음': 'none', '미제출': 'none' }[t] || '')}>{t}</span>

// 사건 공유: 변호사·손해사정인이 읽기만 하는 화면의 시연판.
// 이 화면은 지금 이 브라우저에서 [맞음]을 누른 상태를 그대로 보여준다. 고치는 버튼은 없다.
export default function Share({ d, tl, cm, tlOk, cmOk, aiRatio, aiRatioOk, chk }) {
  const tlRows = tl ? tl.items.map(i => ({ ...i, st: tlOk[i.no] ? '확정' : '미확정' })) : []
  const cmRows = cm ? cm.nodes.map(n => ({ ...n, st: n.state === '미확정' && cmOk[n.id] ? '확정' : n.state })) : []
  const nConf = tlRows.filter(r => r.st === '확정').length + cmRows.filter(r => r.st === '확정').length + (aiRatioOk ? 1 : 0)
  const nOpen = tlRows.filter(r => r.st === '미확정').length + cmRows.filter(r => r.st === '미확정').length + (aiRatio && aiRatio.candidate && !aiRatioOk ? 1 : 0)
  const miss = chk ? chk.rows.filter(r => r.status === '없음') : []
  const need = chk ? chk.rows.filter(r => r.status === '확인 필요') : []

  return (
    <section className="card">
      <div className="row"><h2>사건 공유 · 전문가 열람 화면</h2><span className="demo">읽기만</span></div>
      <p className="sub">변호사나 손해사정인이 사건을 넘겨받아 읽는 화면입니다. 이 화면에는 고치는 버튼이 없습니다.
        시연판에는 초대 보내기와 로그인이 없고, 지금 이 화면에서 [맞음]을 누른 상태가 그대로 보입니다. 새로 고치면 [맞음]은 사라집니다.</p>
      <p className="fixed">법률 자문이 아닙니다. 판단은 변호사와 당사자가 합니다. 이 화면의 점수나 표시는 자료가 갖춰진 정도일 뿐 사건의 결과와 관계가 없습니다.</p>

      <div className="card row"><div><div className="sub">사건</div><strong>사건 {d.case.id} {d.case.title}</strong><div>사고일 <strong>{d.case.accident_date}</strong> · 사건 1건의 자료 {d.case.documents}개 · 원본 봉인</div></div>
        <div style={{ textAlign: 'right' }}><div>확정 <strong>{nConf}개</strong></div><div>미확정 <strong>{nOpen}개</strong></div></div></div>

      <h2>1. 연표</h2>
      {!tl ? <p className="warn">연표를 불러오지 못했습니다.</p> :
        <table><thead><tr><th>번호</th><th>일시</th><th>내용</th><th>출처 · 원문 인용</th><th>상태</th></tr></thead><tbody>
          {tlRows.map(i => { const g = tl.gaps.find(x => x.after === i.no); return <Fragment key={i.no}>
            <tr><td><strong>{i.no}</strong></td><td>{i.when}<div className="sub">{i.clock}</div></td><td>{i.title}</td>
              <td className="sub">출처: {i.source}<div>{i.quote_ok ? <>원문 인용: “{i.quote}”</> : <span className="warn">{i.quote}</span>}</div></td>
              <td><B t={i.st} /></td></tr>
            {g && <tr><td colSpan={5} className="sub">↓ {g.text} ({g.basis}, 프로그램 계산)</td></tr>}</Fragment> })}</tbody></table>}

      <h2 style={{ marginTop: 14 }}>2. 근인맵 노드</h2>
      {!cm ? <p className="warn">근인맵을 불러오지 못했습니다.</p> : <>
        <p className="fixed">{cm.notice}</p>
        <table><thead><tr><th>번호</th><th>가지</th><th>내용</th><th>출처 · 원문 인용</th><th>상태</th></tr></thead><tbody>
          {cmRows.map(n => <tr key={n.id}><td><strong>{n.id}</strong></td><td>{n.branch}</td><td>{n.label}<div className="sub">{n.said_by} · {n.time}</div></td>
            <td className="sub">{n.sources.length ? n.sources.map((s, k) => <div key={k}>{s.doc}: {s.ok ? <>“{s.quote}”</> : <span className="warn">원문 인용 확인 불가</span>}</div>) : n.none_note}</td>
            <td><B t={n.st} /></td></tr>)}</tbody></table></>}

      <h2 style={{ marginTop: 14 }}>3. 금액</h2>
      <table><tbody>
        <tr><td>문서 합계란</td><td className="n">{won(d.calc.doc_total)}</td></tr>
        <tr><td className="fixed">프로그램 재계산</td><td className="n fixed">{won(d.calc.recount)}</td></tr>
        <tr><td className="warn">차이</td><td className="n warn">{won(Math.abs(d.calc.diff))} ({d.calc.diff_text}) {d.calc.diff !== 0 && <B t="불일치" />}</td></tr></tbody></table>
      <p className="sub">{d.calc.note} 제출된 서류로 뒷받침되는 금액의 합이며 인정액이 아닙니다.</p>

      <h2>4. 추정 비율</h2>
      {aiRatio && aiRatio.candidate ? <div className="card" style={{ borderStyle: aiRatioOk ? 'solid' : 'dashed' }}>
        <div className="row"><span className="big">갑 {aiRatio.candidate.gap} : 을 {aiRatio.candidate.eul}</span><B t={aiRatioOk ? '확정' : '미확정'} /></div>
        <div>{aiRatio.candidate.type_no} · {aiRatio.candidate.situation}</div>
        <div className="sub">자료 인용: “{aiRatio.candidate.quote}” · 출처: {aiRatio.doc} · 기준표: {aiRatio.source} 쪽 {aiRatio.candidate.page}</div>
        <div className="sub">AI가 제시한 추정입니다. 최종 판단은 변호사 또는 당사자가 합니다.</div></div>
        : <p className="sub">아직 제시된 추정 비율이 없습니다. [자료 추천] 탭의 시연용 비율 기능에서 [AI로 비율 제시]를 누르면 생깁니다.</p>}

      <h2 style={{ marginTop: 14 }}>5. 빠진 자료</h2>
      {!chk ? <p className="sub">불러오는 중</p> : <>
        <p className="fixed">{chk.type.id} {chk.type.name} · 핵심 증빙 {chk.total}개 중 {chk.have}개 있음 (누락 {miss.length}개 · 확인 필요 {need.length}개)</p>
        <p className="sub">{miss.map(r => `${r.no} ${r.name}`).join(' · ') || '없음'}</p>
        <p className="sub">유형은 사람이 [이 사고 유형으로 확인]을 누르기 전에는 미확정입니다.</p></>}
    </section>
  )
}
