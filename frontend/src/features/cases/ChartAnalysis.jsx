import { useEffect, useState } from 'react'
import ExtraMaterial, { FileRow } from './ExtraMaterial.jsx'
import EstimateReview, { Help } from './EstimateReview.jsx'
import { saveSelectedChart } from './CaseTypeSelection.jsx'
import { ChoiceChips, confirmDialog } from '../../components/ui.jsx'

// 화면에 보이는 상태 글자만 바꾼다. 내부 값은 그대로 둔다.
const shownStatus = text => String(text).replace('조건상 후보', '조건이 맞는 후보')

export default function ChartAnalysis({ analysis, estimateReviews = [], caseId, onChanged, onEditType, readOnly = false, fileBase = `/api/cases/${caseId}/files`, onDirtyChange }) {
  const [facts, setFacts] = useState({})
  const [focusKey, setFocusKey] = useState(0)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [saved, setSaved] = useState(false)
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
    const label = option.chart_no === 'other' ? option.name : `${option.display_no || option.chart_no} · ${option.name}`
    if (!await confirmDialog({ title: `'${label}' 유형으로 바꿀까요?`, body: dirty ? '저장하지 않은 확인 사실은 사라집니다.' : '', action: '바꾸기' })) return
    setTypeBusy(option.chart_no); setTypeError('')
    try {
      if (await saveSelectedChart(caseId, option.chart_no)) await onChanged()
    } catch (cause) { setTypeError(cause.message) } finally { setTypeBusy('') }
  }
  const save = async () => {
    setBusy(true); setError(''); setSaved(false)
    try {
      const response = await fetch(`/api/cases/${caseId}/chart-facts`, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(facts) })
      const result = await response.json()
      if (!response.ok) throw new Error(result.detail || '확인 사실을 저장하지 못했습니다.')
      await onChanged()
      setSaved(true)
    } catch (cause) { setError(cause.message) } finally { setBusy(false) }
  }
  useEffect(() => { if (dirty) setSaved(false) }, [dirty])
  if (!analysis.selected_chart && !readOnly) return <section className="card"><h2>자료 추천</h2><p>사고유형을 고르면 자료 목록이 열립니다.</p><button className="solid-button" type="button" onClick={onEditType}>사고유형 선택하기</button></section>
  return <div className="chart-analysis">
    <div className="chart-top">
    <section className="card"><div className="row"><div><h2>자료 추천</h2><p className="sub">{analysis.selected_chart ? `선택 유형: ${analysis.selected_chart.chart_no === 'other' ? '' : `${analysis.selected_chart.display_no || analysis.selected_chart.chart_no} · `}${analysis.selected_chart.name}` : '선택된 유형 없음'}</p></div><span className="badge">{shownStatus(analysis.status)}</span></div>
      <p className="sub">{analysis.scope_note}</p><p className="sub">기준 출처: <a href={analysis.source_url} target="_blank" rel="noreferrer">손해보험협회 기준정보 자료실</a> · 도표 링크 확인일 {analysis.checked_at}</p>
      {!readOnly && <><h3 className="type-list-title">사고유형 수정</h3>
        <ul className="type-list">{analysis.selection_options.map(row => <li key={row.chart_no}><strong>{row.chart_no === 'other' ? '' : row.display_no || row.chart_no}</strong><span>{row.name}</span>
          {row.chart_no === analysis.selected_chart_no ? <em>선택됨</em> : <button type="button" className="cmbtn btn-sm" aria-label={`${row.name} 유형으로 변경`} onClick={() => changeType(row)} disabled={Boolean(typeBusy)}>{typeBusy === row.chart_no ? '저장 중…' : '변경'}</button>}</li>)}</ul>
        {typeError && <p role="alert" className="warn">{typeError}</p>}</>}
    </section>
    <section className="card"><h2>사고 상황 확인</h2><p className="sub">자동으로 읽은 값입니다. 고치면 추천 자료가 다시 계산됩니다.</p>
      <div className="fact-list">{analysis.facts.filter(f => f.relevant).map(f => <div className="fact-row" key={f.key}>
        <div className="fact-head"><strong id={`fact-${f.key}`}>{f.label}</strong><span className="sub">{f.source}</span></div>
        <ChoiceChips name={`fact-${f.key}`} labelledBy={`fact-${f.key}`} options={Object.entries(f.options)} value={facts[f.key] || 'unknown'} disabled={readOnly}
          onChange={value => setFacts(current => ({ ...current, [f.key]: value }))} /></div>)}</div>
      {!readOnly && dirty && <p className="warn" role="status">저장하지 않은 변경이 있습니다.</p>}
      {!readOnly && <button className="solid-button" onClick={save} disabled={busy || !dirty}>{busy ? '저장 중…' : '저장'}</button>}{!readOnly && !dirty && !saved && <p className="need-hint">값을 바꾸면 저장할 수 있습니다.</p>}{saved && !dirty && <p className="save-done" role="status">저장했습니다. 추천 자료를 다시 계산했어요.</p>}{error && <p role="alert" className="warn">{error}</p>}</section>
    </div>
    {analysis.selected_chart && <><section className="card"><h2>추천 자료</h2><p className="sub">공식 제출 목록이 아닌 확인용 추천입니다. 파일 10MB, 영상 100MB까지.</p>
      {analysis.recommendations.length ? <div className="material-list">{analysis.recommendations.filter(row => readOnly || row.evidence_code !== 'E16').map(row => <FileRow key={row.id} name={row.name} head={<><strong>{row.name}</strong><Help label={`${row.name} 설명`}>{row.fact} 확인 · {row.reason}</Help></>} headers={() => ({ 'X-Evidence-Code': row.evidence_code })} files={row.files} caseId={caseId} fileBase={fileBase} onChanged={onChanged} readOnly={readOnly} confirmedFileIds={estimateReviews.filter(r => r.confirmed_at).map(r => r.file_id)} onSaved={row.evidence_code === 'E16' ? () => setFocusKey(k => k + 1) : undefined} />)}</div> : <p>이 유형에 연결된 추천 자료가 없습니다.</p>}</section>
      {!readOnly && <EstimateReview row={analysis.recommendations.find(row => row.evidence_code === 'E16')} reviews={estimateReviews} caseId={caseId} onChanged={onChanged} focusKey={focusKey} onDirtyChange={setEstimateDirty} onSaved={() => setFocusKey(k => k + 1)} />}
      <ExtraMaterial files={analysis.extra_files || []} unrecommendedFiles={analysis.unrecommended_files || []} caseId={caseId} fileBase={fileBase} onChanged={onChanged} readOnly={readOnly} /></>}
  </div>
}
