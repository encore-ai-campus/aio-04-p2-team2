import { useEffect, useState } from 'react'

function ReviewForm({ file, review, caseId, onChanged }) {
  const [date, setDate] = useState(review?.estimate_date || '')
  const [total, setTotal] = useState(review?.document_total ?? '')
  const [items, setItems] = useState(review?.items || [])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => {
    setDate(review?.estimate_date || '')
    setTotal(review?.document_total ?? '')
    setItems(review?.items || [])
  }, [review?.updated_at, file.sha256])
  const change = (index, key, value) => setItems(current => current.map((row, i) => i === index ? { ...row, [key]: value } : row))
  const save = async () => {
    setBusy(true); setError('')
    try {
      const body = { estimate_date: date, document_total: total === '' ? null : Number(total),
        items: items.map(row => ({ name: row.name.trim(), amount: Number(row.amount) })) }
      const response = await fetch(`/api/cases/${caseId}/estimates/${file.id}`, {
        method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
      if (!response.ok) throw new Error((await response.json()).detail || '견적 확인값을 저장하지 못했습니다.')
      await onChanged()
    } catch (cause) { setError(cause.message) } finally { setBusy(false) }
  }
  return <div className="estimate-review">
    <div className="row"><strong>{file.title || file.name}</strong><span className="badge">{review?.confirmed_at ? '사용자 확인' : '확인 전'}</span></div>
    <p className="sub">{review?.extraction_note || '원본을 보며 항목과 금액을 입력해 주세요.'} 자동 추출값은 계산에 바로 사용되지 않습니다.</p>
    <div className="estimate-meta"><label>견적일<input type="date" value={date} onChange={e => setDate(e.target.value)} /></label>
      <label>문서 합계(원)<input type="number" min="0" value={total} onChange={e => setTotal(e.target.value)} placeholder="원본에 없으면 비워두기" /></label></div>
    <strong>수리 항목·금액</strong>
    {items.map((row, index) => <div className="estimate-row" key={index}>
      <input aria-label={`견적 항목 ${index + 1}`} value={row.name} onChange={e => change(index, 'name', e.target.value)} placeholder="항목명" />
      <input aria-label={`견적 금액 ${index + 1}`} type="number" min="0" value={row.amount} onChange={e => change(index, 'amount', e.target.value)} placeholder="금액(원)" />
      <button className="text-button" type="button" onClick={() => setItems(current => current.filter((_, i) => i !== index))}>삭제</button></div>)}
    <button className="pick cmbtn" type="button" onClick={() => setItems(current => [...current, { name: '', amount: '' }])} disabled={items.length >= 50}>항목 추가</button>{' '}
    <button className="solid-button" type="button" onClick={save} disabled={busy || !items.length || items.some(row => !row.name.trim() || row.amount === '')}>{busy ? '저장 중…' : '원본 대조 후 확인 저장'}</button>
    {error && <p role="alert" className="warn">{error}</p>}
  </div>
}

export default function EstimateReview({ files, reviews, caseId, onChanged }) {
  return <section className="card"><h2>견적서 확인</h2><p className="sub">위의 ‘수리견적서·수리내역서·영수증’에 파일을 올린 뒤 원본의 항목과 금액을 확인해 주세요. 확인한 최신 견적서 한 건만 분석 결과의 계산표에 반영됩니다.</p>
    {files.length ? files.map(file => <ReviewForm key={file.id} file={file} review={reviews.find(row => row.file_id === file.id)} caseId={caseId} onChanged={onChanged} />) : <p>수리 견적서 파일을 올리면 확인 입력이 열립니다.</p>}
  </section>
}
