import { useEffect, useState } from 'react'
import ExtraMaterial, { FileRow } from './ExtraMaterial.jsx'
import EstimateReview, { Help } from './EstimateReview.jsx'
import { saveSelectedChart } from './CaseTypeSelection.jsx'

// 조건 목록의 상태를 쉬운 말로 바꾼다
const CONDITION_WORDS = { 부합: '맞음', 불일치: '다름', 미상: '확인 안 됨' }
// 화면에 보이는 상태 글자만 바꾼다. 내부 값은 그대로 둔다.
const shownStatus = text => String(text).replace('조건상 후보', '조건이 맞는 후보')

export default function ChartAnalysis({ analysis, estimateReviews = [], caseId, onChanged, onEditType, readOnly = false, fileBase = `/api/cases/${caseId}/files`, onDirtyChange, loading = false, progress = 0 }) {
  const [facts, setFacts] = useState({})
  const [focusKey, setFocusKey] = useState(0)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => { setFacts(Object.fromEntries(analysis.facts.map(f => [f.key, f.value]))) }, [analysis])
  const dirty = analysis.facts.some(f => f.relevant && (facts[f.key] ?? f.value) !== f.value)
  const [estimateDirty, setEstimateDirty] = useState(false)
  const unsaved = dirty || estimateDirty  // 확인 사실이나 견적서 입력값을 아직 저장하지 않았다
  useEffect(() => { onDirtyChange?.(unsaved); return () => onDirtyChange?.(false) }, [unsaved])  // 앱 안에서 화면을 옮길 때 묻는 데 쓴다
  useEffect(() => { // 저장하지 않은 값이 있으면 탭을 닫거나 새로고침할 때 경고한다
    if (!unsaved) return undefined
    const warn = e => { e.preventDefault(); e.returnValue = '' }
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [unsaved])
  useEffect(() => { // 박스를 빗나가게 놓으면 브라우저가 그 파일을 열어 화면을 떠나므로 막는다. 파일 선택칸에 놓는 것은 그대로 둔다.
    if (readOnly) return undefined
    const stay = e => { if (e.dataTransfer?.types.includes('Files') && e.target.type !== 'file') e.preventDefault() }
    window.addEventListener('dragover', stay); window.addEventListener('drop', stay)
    return () => { window.removeEventListener('dragover', stay); window.removeEventListener('drop', stay) }
  }, [readOnly])
  const [typeBusy, setTypeBusy] = useState('')
  const [typeError, setTypeError] = useState('')
  const changeType = async option => {
    const label = option.chart_no === 'other' ? option.name : `${option.chart_no} · ${option.name}`
    if (!window.confirm(`'${label}' 유형으로 바꿀까요?${dirty ? '\n저장하지 않은 확인 사실은 사라집니다.' : ''}`)) return
    setTypeBusy(option.chart_no); setTypeError('')
    try {
      if (await saveSelectedChart(caseId, option.chart_no)) await onChanged()
    } catch (cause) { setTypeError(cause.message) } finally { setTypeBusy('') }
  }
  const save = async () => {
    setBusy(true); setError('')
    try {
      const response = await fetch(`/api/cases/${caseId}/chart-facts`, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(facts) })
      const result = await response.json()
      if (!response.ok) throw new Error(result.detail || '확인 사실을 저장하지 못했습니다.')
      await onChanged()
    } catch (cause) { setError(cause.message) } finally { setBusy(false) }
  }
  if (!analysis.selected_chart && !readOnly) return <section className="card"><h2>자료 추천</h2><p>사고유형을 선택하면 해당 유형에 맞는 자료 목록과 업로드 기능이 열립니다.</p><button className="solid-button" type="button" onClick={onEditType}>사건 입력에서 유형 선택</button></section>
  const selectedCandidate = analysis.candidates.find(row => row.chart_no === analysis.selected_chart_no)
  const shownCandidates = analysis.selected_chart ? selectedCandidate ? [selectedCandidate] : [] : analysis.candidates
  return <div className="chart-analysis">
    <div className="chart-top">
    <section className="card"><div className="row"><div><h2>자료 추천</h2><p className="sub">{analysis.selected_chart ? `선택 유형: ${analysis.selected_chart.chart_no === 'other' ? '' : `${analysis.selected_chart.chart_no} · `}${analysis.selected_chart.name}` : '선택된 유형 없음'}</p></div><span className="badge">{shownStatus(analysis.status)}</span></div>
      <p className="sub">{analysis.scope_note}</p><p className="sub">기준 출처: <a href={analysis.source_url} target="_blank" rel="noreferrer">손해보험협회 기준정보 자료실</a> · 도표 링크 확인일 {analysis.checked_at}</p>
      {!readOnly && <><h3 className="type-list-title">사고유형 수정</h3>
        <ul className="type-list">{analysis.selection_options.map(row => <li key={row.chart_no}><strong>{row.chart_no === 'other' ? '' : row.chart_no}</strong><span>{row.name}</span>
          {row.chart_no === analysis.selected_chart_no ? <em>선택됨</em> : <button type="button" aria-label={`${row.name} 유형으로 변경`} onClick={() => changeType(row)} disabled={Boolean(typeBusy)}>{typeBusy === row.chart_no ? '저장 중…' : '변경'}</button>}</li>)}</ul>
        {typeError && <p role="alert" className="warn">{typeError}</p>}</>}
    </section>
    <section className="card"><h2>사고 상황 확인</h2><p className="sub">문장 단서는 자동 추출한 결과입니다. 직접 확인한 값으로 고치면 후보와 추천 자료가 다시 계산됩니다.</p>
      <div className="fact-grid">{analysis.facts.filter(f => f.relevant).map(f => <label key={f.key}>{f.label}<select value={facts[f.key] || 'unknown'} disabled={readOnly} onChange={e => setFacts(current => ({ ...current, [f.key]: e.target.value }))}>{Object.entries(f.options).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select><span className="sub">{f.source}</span></label>)}</div>
      {!readOnly && dirty && <p className="warn" role="status">저장하지 않은 변경이 있습니다. 저장해야 후보와 추천 자료가 다시 계산됩니다.</p>}
      {!readOnly && <button className="solid-button" onClick={save} disabled={busy || !dirty}>{busy ? '저장 중…' : '저장'}</button>}{error && <p role="alert" className="warn">{error}</p>}</section>
    </div>
    <section className="card"><h2>{analysis.selected_chart ? '예상 과실 비율 (참고용으로 확인하시길 바랍니다)' : '적용 가능 도표 후보'}</h2><p className="sub">조건이 불일치하거나 확인 안 됨이면 적용을 확정하지 않습니다. 공식 도표 원문과 예외를 확인해 주세요.</p>
      {loading ? <div className="analysis-loading" role="status"><span className="spinner" aria-hidden="true" /><p>불러오는 중… {progress}%</p><progress max="100" value={progress} aria-label="불러오기 진행률" /></div>
      : <>{analysis.selected_chart && !analysis.result_summary && <p className="sub">확인되는 정보가 없습니다. 공식 도표를 확인해 보실 수 있습니다.</p>}
        {analysis.result_summary && <div className="result-summary"><p><strong>기본 책임 비율</strong> · 내 차 {analysis.result_summary.base.A}% · 상대 차 {analysis.result_summary.base.B}%</p><p><strong>상황</strong> · 내 차 {analysis.result_summary.situation.A} · 상대 차 {analysis.result_summary.situation.B}</p><p><strong>최종 책임 비율</strong> · 내 차 {analysis.result_summary.final.A}% · 상대 차 {analysis.result_summary.final.B}%</p></div>}
      {shownCandidates.length ? shownCandidates.map(c => <article className="chart-candidate" key={c.chart_no}><div className="row"><strong>{c.chart_no} · {c.name}</strong><span className="badge">{shownStatus(c.status)}</span></div><ul>{c.conditions.map(item => <li key={item.label}>{item.label}: <strong>{CONDITION_WORDS[item.status] || item.status}</strong></li>)}</ul>{!analysis.selected_chart && <a href={c.source_url} target="_blank" rel="noreferrer">공식 도표 확인</a>}</article>) : <p>{analysis.selected_chart_no === 'other' ? '공식 색인에 해당하는 도표가 없어 담당자 검토가 필요합니다.' : '현재 입력 내용과 선택 유형의 조건을 다시 확인해 주세요.'}</p>}
        {analysis.selected_chart && <a href={analysis.selected_chart.source_url} target="_blank" rel="noreferrer">공식 도표 확인</a>}</>}</section>
    {analysis.selected_chart && <><section className="card"><h2>추천 자료</h2><p className="sub">선택한 유형의 사실을 확인하기 위한 추천입니다. 공식 필수 제출 목록은 아닙니다. TXT·PDF·PNG·JPG는 10MB, MP4·MOV 영상은 100MB까지 저장됩니다.</p>
      {analysis.recommendations.length ? <div className="material-list">{analysis.recommendations.filter(row => readOnly || row.evidence_code !== 'E16').map(row => <FileRow key={row.id} name={row.name} head={<><strong>{row.name}</strong><Help label={`${row.name} 설명`}>{row.fact} 확인 · {row.reason}</Help></>} headers={() => ({ 'X-Evidence-Code': row.evidence_code })} files={row.files} caseId={caseId} fileBase={fileBase} onChanged={onChanged} readOnly={readOnly} confirmedFileIds={estimateReviews.filter(r => r.confirmed_at).map(r => r.file_id)} onSaved={row.evidence_code === 'E16' ? () => setFocusKey(k => k + 1) : undefined} />)}</div> : <p>이 유형에 연결된 추천 자료가 없습니다.</p>}</section>
      {!readOnly && <EstimateReview row={analysis.recommendations.find(row => row.evidence_code === 'E16')} reviews={estimateReviews} caseId={caseId} onChanged={onChanged} focusKey={focusKey} onDirtyChange={setEstimateDirty} onSaved={() => setFocusKey(k => k + 1)} />}
      <ExtraMaterial files={analysis.extra_files || []} unrecommendedFiles={analysis.unrecommended_files || []} caseId={caseId} fileBase={fileBase} onChanged={onChanged} readOnly={readOnly} /></>}
  </div>
}
