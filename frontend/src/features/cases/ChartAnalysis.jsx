import { useEffect, useState } from 'react'
import ExtraMaterial from './ExtraMaterial.jsx'
import EstimateReview from './EstimateReview.jsx'

const MB = 1024 * 1024
const ALLOWED = ['txt', 'pdf', 'png', 'jpg', 'jpeg', 'mp4', 'mov']
// 서버(materials.py)의 제한과 같은 값: 영상 100MB, 그 밖 10MB
const limitOf = ext => (ext === 'mp4' || ext === 'mov') ? 100 * MB : 10 * MB
const checkFile = file => {
  const ext = file.name.split('.').pop().toLowerCase()
  if (!ALLOWED.includes(ext)) return `.${ext} 파일은 올릴 수 없습니다. (${ALLOWED.join(', ')})`
  if (file.size > limitOf(ext)) return `파일이 ${limitOf(ext) / MB}MB를 넘습니다. (현재 ${(file.size / MB).toFixed(1)}MB)`
  return ''
}
// fetch는 올리는 진행률을 알 수 없어 XMLHttpRequest로 보낸다.
const sendFile = (url, method, file, code, onProgress) => new Promise((resolve, reject) => {
  const xhr = new XMLHttpRequest()
  xhr.open(method, url)
  xhr.setRequestHeader('X-File-Name', encodeURIComponent(file.name))
  xhr.setRequestHeader('X-Evidence-Code', code)
  xhr.setRequestHeader('Content-Type', 'application/octet-stream')
  xhr.upload.onprogress = e => e.lengthComputable && onProgress(Math.round(e.loaded / e.total * 100))
  xhr.onerror = () => reject(new Error('네트워크 오류로 파일을 올리지 못했습니다. 다시 시도해 주세요.'))
  xhr.onload = () => {
    let result = {}
    try { result = JSON.parse(xhr.responseText) } catch { /* 본문 없음 */ }
    xhr.status >= 200 && xhr.status < 300 ? resolve(result) : reject(new Error(result.detail || '파일을 저장하지 못했습니다.'))
  }
  xhr.send(file)
})

function MaterialRow({ row, caseId, onChanged, readOnly, fileBase, confirmedFileIds = [], onEstimateSaved }) {
  const [selected, setSelected] = useState(null)
  const [replaceId, setReplaceId] = useState('')
  const [busy, setBusy] = useState(false)
  const [progress, setProgress] = useState(0)
  const [error, setError] = useState('')
  const pick = file => {
    const problem = file ? checkFile(file) : ''
    setError(problem); setSelected(file && !problem ? file : null)
  }
  const send = async () => {
    if (!selected) return
    if (replaceId && confirmedFileIds.includes(replaceId) &&
        !window.confirm('견적서를 교체하면 새 파일 내용으로 견적 정보가 변경됩니다.\n계산표·수리 견적일·견적서 합계·근인맵의 견적 값도 함께 바뀌며, 새 내용을 다시 확인해야 합니다. 교체할까요?')) return
    setBusy(true); setError(''); setProgress(0)
    try {
      await sendFile(`/api/cases/${caseId}/files${replaceId ? `/${replaceId}` : ''}`, replaceId ? 'PUT' : 'POST', selected, row.evidence_code, setProgress)
      setSelected(null); setReplaceId(''); await onChanged()
      if (row.evidence_code === 'E16') onEstimateSaved?.()
    } catch (cause) { setError(cause.message) } finally { setBusy(false) }
  }
  const remove = async file => {
    if (!window.confirm(`'${file.name}' 파일을 삭제할까요?`)) return
    setBusy(true); setError('')
    try {
      const response = await fetch(`/api/cases/${caseId}/files/${file.id}`, { method: 'DELETE' })
      if (!response.ok) throw new Error((await response.json()).detail || '삭제하지 못했습니다.')
      await onChanged()
    } catch (cause) { setError(cause.message) } finally { setBusy(false) }
  }
  return <div className="material-row">
    <div><strong>{row.name}</strong><span className="sub">{row.fact} 확인 · {row.reason}</span></div>
    <div className="material-actions">
      {row.files.map(file => <div className="material-file" key={file.id}><span title={file.sha256}>{file.name}</span>
        <a href={`${fileBase}/${file.id}`}>다운로드</a>
        {!readOnly && <><button type="button" onClick={() => { setReplaceId(file.id); setSelected(null) }} disabled={busy}>수정·교체</button><button type="button" onClick={() => remove(file)} disabled={busy}>삭제</button></>}
      </div>)}
      {!readOnly && <div className="material-upload">{replaceId && <span className="sub">새 파일로 수정</span>}
        <input aria-label={`${row.name} 파일 선택`} type="file" accept=".txt,.pdf,.png,.jpg,.jpeg,.mp4,.mov" key={`${row.id}:${replaceId}:${row.files.length}`} onChange={e => pick(e.target.files[0] || null)} />
        <button className="pick cmbtn" type="button" onClick={send} disabled={!selected || busy}>{busy ? (progress < 100 ? `올리는 중 ${progress}%` : '저장 중…') : replaceId ? '교체 저장' : '업로드'}</button>
        {busy && <progress max="100" value={progress} aria-label="업로드 진행률" />}
        {replaceId && <button type="button" onClick={() => { setReplaceId(''); setSelected(null) }}>취소</button>}
      </div>}
      {error && <span role="alert" className="warn">{error}</span>}
    </div>
  </div>
}

export default function ChartAnalysis({ analysis, estimateReviews = [], caseId, onChanged, onEditType, readOnly = false, fileBase = `/api/cases/${caseId}/files` }) {
  const [facts, setFacts] = useState({})
  const [focusKey, setFocusKey] = useState(0)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => { setFacts(Object.fromEntries(analysis.facts.map(f => [f.key, f.value]))) }, [analysis])
  const dirty = analysis.facts.some(f => f.relevant && (facts[f.key] ?? f.value) !== f.value)
  useEffect(() => { // 저장하지 않은 확인 사실이 있으면 탭을 닫거나 새로고침할 때 경고한다
    if (!dirty) return undefined
    const warn = e => { e.preventDefault(); e.returnValue = '' }
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [dirty])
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
    <section className="card"><div className="row"><div><h2>자료 추천</h2><p className="sub">{analysis.selected_chart ? `선택 유형: ${analysis.selected_chart.chart_no === 'other' ? '' : `${analysis.selected_chart.chart_no} · `}${analysis.selected_chart.name}` : '선택된 유형 없음'}</p></div><span className="badge">{analysis.status}</span></div>
      {onEditType && !readOnly && <button type="button" className="text-button" onClick={onEditType}>사고유형 수정</button>}
      <p className="sub">{analysis.scope_note}</p><p className="sub">기준 출처: <a href={analysis.source_url} target="_blank" rel="noreferrer">손해보험협회 기준정보 자료실</a> · 도표 링크 확인일 {analysis.checked_at}</p></section>
    <section className="card"><h2>확인된 사실과 미상 사실</h2><p className="sub">문장 단서는 자동 추출한 초안입니다. 직접 확인한 값으로 고치면 후보와 추천 자료가 다시 계산됩니다.</p>
      <div className="fact-grid">{analysis.facts.filter(f => f.relevant).map(f => <label key={f.key}>{f.label}<select value={facts[f.key] || 'unknown'} disabled={readOnly} onChange={e => setFacts(current => ({ ...current, [f.key]: e.target.value }))}>{Object.entries(f.options).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select><span className="sub">{f.source}</span></label>)}</div>
      {!readOnly && dirty && <p className="warn" role="status">저장하지 않은 변경이 있습니다. 저장해야 후보와 추천 자료가 다시 계산됩니다.</p>}
      {!readOnly && <button className="solid-button" onClick={save} disabled={busy || !dirty}>{busy ? '저장 중…' : '확인 사실 저장'}</button>}{error && <p role="alert" className="warn">{error}</p>}</section>
    <section className="card"><h2>{analysis.selected_chart ? '선택 유형의 적용 조건' : '적용 가능 도표 후보'}</h2><p className="sub">조건이 불일치하거나 미상이면 적용을 확정하지 않습니다. 공식 도표 원문과 예외를 확인해 주세요.</p>
      {shownCandidates.length ? shownCandidates.map(c => <article className="chart-candidate" key={c.chart_no}><div className="row"><strong>{c.chart_no} · {c.name}</strong><span className="badge">{c.status}</span></div><ul>{c.conditions.map(item => <li key={item.label}>{item.label}: <strong>{item.status}</strong></li>)}</ul><a href={c.source_url} target="_blank" rel="noreferrer">공식 도표 확인</a></article>) : <p>{analysis.selected_chart_no === 'other' ? '공식 색인에 해당하는 도표가 없어 담당자 검토가 필요합니다.' : '현재 입력 내용과 선택 유형의 조건을 다시 확인해 주세요.'}</p>}</section>
    {analysis.selected_chart && <><section className="card"><h2>추천 자료</h2><p className="sub">선택한 유형의 사실을 확인하기 위한 추천입니다. 공식 필수 제출 목록은 아닙니다. TXT·PDF·PNG·JPG는 10MB, MP4·MOV 영상은 100MB까지 저장됩니다.</p>
      {analysis.recommendations.length ? <div className="material-list">{analysis.recommendations.map(row => <MaterialRow key={row.id} row={row} caseId={caseId} onChanged={onChanged} readOnly={readOnly} fileBase={fileBase} confirmedFileIds={estimateReviews.filter(r => r.confirmed_at).map(r => r.file_id)} onEstimateSaved={() => setFocusKey(k => k + 1)} />)}</div> : <p>이 유형에 연결된 추천 자료가 없습니다.</p>}</section>
      {!readOnly && <EstimateReview files={analysis.recommendations.find(row => row.evidence_code === 'E16')?.files || []} reviews={estimateReviews} caseId={caseId} onChanged={onChanged} focusKey={focusKey} />}
      <ExtraMaterial files={analysis.extra_files || []} unrecommendedFiles={analysis.unrecommended_files || []} caseId={caseId} fileBase={fileBase} onChanged={onChanged} readOnly={readOnly} /></>}
  </div>
}
