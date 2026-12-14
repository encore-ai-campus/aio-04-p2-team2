import { useEffect, useRef, useState } from 'react'
import AnalysisTabs from '../../../components/AnalysisTabs.jsx'
import CauseMap from '../../../components/CauseMap.jsx'
import { won } from './format.js'
import TimebandAi from './TimebandAi.jsx'
import CausemapAi from './CausemapAi.jsx'
import CalcCheck from './CalcCheck.jsx'
import RatioTab from './RatioTab.jsx'
import ChartCandidates from './ChartCandidates.jsx'
import DraftAll from './DraftAll.jsx'

export default function AnalysisResultTab({ item, view, active, onChange, selectedTimeline, selectedNode, onSelectNode, onTimeline, onRefresh, readOnly = false, fileBase = `/api/cases/${item.id}/files` }) {
  const sharedTimebandRef = useRef(null)
  const [draftRound, setDraftRound] = useState(0)
  const [ratioRound, setRatioRound] = useState(0)
  const { timeline, calc, causemap } = view
  const selectedKey = timeline.find(row => row.no === selectedTimeline)?.key
  useEffect(() => {
    if (readOnly && active === '타임밴드' && selectedTimeline != null) sharedTimebandRef.current?.querySelector('tr.sel')?.scrollIntoView({ behavior: 'smooth', block: 'center' })
  }, [readOnly, active, selectedTimeline])
  const originalMap = causemap.nodes.length ? <CauseMap cm={causemap} sel={selectedNode} setSel={onSelectNode} ok={{}} fileBase={fileBase} goTimeline={onTimeline} readOnly /> : <section className="card"><h2>사고 경위 맵</h2><p>사고 경위를 입력하면 결과 노드가 표시됩니다.</p></section>
  return <>
    {!readOnly && <DraftAll caseId={item.id} hasStatement={Boolean(view.input?.statement)} onDone={() => { setDraftRound(n => n + 1); return onRefresh?.() }} />}
    <AnalysisTabs active={active} onChange={onChange} />
    {/* 타임밴드: 입력값과 자료에서 찾은 시점을 한 표에. 공유 화면은 입력값과 확인한 시점만 보여 준다. */}
    {active === '타임밴드' && (readOnly
      ? <section ref={sharedTimebandRef} className="card"><h2>타임밴드</h2><p className="sub">입력한 날짜·시각과 사용자가 확인한 자료 시점입니다.</p>
        <table><thead><tr><th>번호</th><th>일자</th><th>시각</th><th>내용</th><th>출처</th></tr></thead><tbody>{timeline.map(row => <tr key={row.no} className={selectedTimeline === row.no ? 'sel' : ''}><td>{row.no}</td><td>{row.when}</td><td>{row.clock || '미입력'}</td><td>{row.title}</td><td>{row.source}{row.quote && <><br /><span className="sub">“{row.quote}”</span></>}</td></tr>)}</tbody></table></section>
      : <TimebandAi key={draftRound} caseId={item.id} inputRows={timeline.filter(row => row.kind === '입력')} selectedKey={selectedKey} onChanged={onRefresh} />)}
    {active === '과실비율 추정' && <ChartCandidates key={'chart-' + draftRound} caseId={item.id} dataBase={fileBase.replace(/\/files$/, '')} readOnly={readOnly} onChange={() => setRatioRound(n => n + 1)} />}
    {active === '과실비율 추정' && <RatioTab key={`ratio-${draftRound}-${ratioRound}`} caseId={item.id} dataBase={fileBase.replace(/\/files$/, '')} readOnly={readOnly} />}
    {active === '계산표·추정 손해액' && <section className="card"><h2>계산표 · 추정 손해액</h2>{calc ? <><p className="sub">출처: {calc.source}{calc.source_file_id && <> · <a href={`${fileBase}/${calc.source_file_id}`}>원본 다운로드</a></>}</p><table><tbody>{calc.items.map((row, index) => <tr key={index}><td>{row.name}</td><td className="n">{won(row.amount)}</td></tr>)}<tr><td>견적서 합계란</td><td className="n">{won(calc.doc_total)}</td></tr><tr><td className="fixed">항목 합계(자동 계산)</td><td className="n fixed">{won(calc.recount)}</td></tr><tr><td>차이</td><td className="n">{calc.diff == null ? '합계 미입력' : `${won(Math.abs(calc.diff))} (${calc.diff_text})`}</td></tr></tbody></table><p className="sub">{calc.note}</p></> : <p>확인된 견적 데이터가 없습니다.{!readOnly && ' [자료 추천]에서 견적서를 올리고 확인해 주세요.'}</p>}</section>}
    {active === '계산표·추정 손해액' && !readOnly && <CalcCheck caseId={item.id} />}
    {active === '사고 경위 맵' && <CausemapAi key={draftRound} caseId={item.id} dataBase={fileBase.replace(/\/files$/, '')} original={originalMap} readOnly={readOnly} />}
  </>
}
