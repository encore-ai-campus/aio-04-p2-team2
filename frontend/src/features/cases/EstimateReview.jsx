import { useEffect, useRef, useState } from 'react'

function ReviewForm({ file, review, caseId, onChanged }) {
  const [date, setDate] = useState(review?.estimate_date || '')
  const [total, setTotal] = useState(review?.document_total ?? '')
  const [items, setItems] = useState(review?.items || [])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [reading, setReading] = useState(false)
  const [aiFilled, setAiFilled] = useState(false)
  useEffect(() => {
    setDate(review?.estimate_date || '')
    setTotal(review?.document_total ?? '')
    setItems(review?.items || [])
    setAiFilled(false)
  }, [review?.updated_at, file.sha256])
  const readable = /\.(pdf|png|jpe?g)$/i.test(file.name)
  const readByAi = async () => {
    if (!window.confirm('견적서 원본이 OpenAI로 전송됩니다. 원본에 있는 이름·차량번호·전화번호도 함께 전송됩니다.\n읽은 값으로 아래 입력칸이 바뀝니다. 계속할까요?')) return
    setReading(true); setError('')
    try {
      const response = await fetch(`/api/cases/${caseId}/estimates/${file.id}/ai-read`, { method: 'POST' })
      const draft = await response.json().catch(() => ({}))
      if (!response.ok) throw new Error(draft.detail || 'AI가 견적서를 읽지 못했습니다.')
      if (!draft.items?.length) throw new Error('견적 항목을 읽지 못했습니다. 원본을 보며 직접 입력해 주세요.')
      setDate(draft.estimate_date); setTotal(draft.document_total ?? ''); setItems(draft.items); setAiFilled(true)
    } catch (cause) { setError(cause.message) } finally { setReading(false) }
  }
  const sum = items.reduce((acc, row) => acc + (Number(row.amount) || 0), 0)
  const gap = total === '' ? null : Number(total) - sum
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
  const confirmed = Boolean(review?.confirmed_at)
  const manual = !confirmed && !items.length  // 글자 추출이 안 돼 초안이 비었다
  return <div className="estimate-review">
    <div className="row"><strong>{file.title || file.name}</strong><span className="badge">{confirmed ? '사용자 확인' : '확인 전'}</span></div>
    {!confirmed && <p role="status" className="warn">{manual ? '입력이 필요합니다. 사진·PDF는 \'AI로 읽기\'를 쓰거나, 원본을 보며 견적일과 항목·금액을 입력한 뒤 ' : '새 견적서입니다. 원본과 대조한 뒤 '}'원본 대조 후 확인 저장'을 눌러야 계산표·근인맵에 반영됩니다.</p>}
    <p className="sub">{review?.extraction_note || '원본을 보며 항목과 금액을 입력해 주세요.'} 자동 추출값은 계산에 바로 사용되지 않습니다.</p>
    {readable && <p><button className="pick cmbtn" type="button" onClick={readByAi} disabled={reading || busy}>{reading ? 'AI가 읽는 중…' : 'AI로 읽기'}</button> <span className="sub">사진은 글자가 똑바로 서게 올려 주세요. 눕거나 거꾸로면 잘못 읽을 수 있습니다.</span></p>}
    {aiFilled && <p role="status" className="warn">AI가 읽은 초안이며 아직 저장되지 않았습니다. 원본과 대조해 주세요.</p>}
    <div className="estimate-meta"><label>견적일<input type="date" value={date} onChange={e => setDate(e.target.value)} /></label>
      <label>문서 합계(원)<input type="number" min="0" value={total} onChange={e => setTotal(e.target.value)} placeholder="원본에 없으면 비워두기" /></label></div>
    <strong>수리 항목·금액</strong>
    {items.map((row, index) => <div className="estimate-row" key={index}>
      <input aria-label={`견적 항목 ${index + 1}`} value={row.name} onChange={e => change(index, 'name', e.target.value)} placeholder="항목명" />
      <input aria-label={`견적 금액 ${index + 1}`} type="number" min="0" value={row.amount} onChange={e => change(index, 'amount', e.target.value)} placeholder="금액(원)" />
      <button className="text-button" type="button" onClick={() => setItems(current => current.filter((_, i) => i !== index))}>삭제</button></div>)}
    {items.length > 0 && <p className={gap ? 'warn' : 'sub'}>항목 합계 {sum.toLocaleString()}원{gap !== null && ` · 문서 합계 ${Number(total).toLocaleString()}원 · ${gap ? `${Math.abs(gap).toLocaleString()}원 차이` : '차이 없음'}`}</p>}
    <button className="pick cmbtn" type="button" onClick={() => setItems(current => [...current, { name: '', amount: '' }])} disabled={items.length >= 50}>항목 추가</button>{' '}
    <button className="solid-button" type="button" onClick={save} disabled={busy || !items.length || items.some(row => !row.name.trim() || row.amount === '')}>{busy ? '저장 중…' : '원본 대조 후 확인 저장'}</button>
    {error && <p role="alert" className="warn">{error}</p>}
  </div>
}

export default function EstimateReview({ files, reviews, caseId, onChanged, focusKey = 0 }) {
  const ref = useRef(null)
  const [flash, setFlash] = useState(false)
  useEffect(() => { // 견적서를 올리거나 교체한 직후 확인 입력칸으로 이동해 잠깐 강조한다
    if (!focusKey) return undefined
    ref.current?.scrollIntoView?.({ behavior: 'smooth', block: 'center' })
    setFlash(true)
    const timer = setTimeout(() => setFlash(false), 2500)
    return () => clearTimeout(timer)
  }, [focusKey])
  return <section ref={ref} className="card" style={flash ? { outline: '3px solid #f5a623', transition: 'outline-color .4s' } : undefined}><h2>견적서 확인</h2><p className="sub">위의 ‘수리견적서·수리내역서·영수증’에 파일을 올린 뒤 원본의 항목과 금액을 확인해 주세요. 확인한 최신 견적서 한 건만 분석 결과의 계산표에 반영됩니다.</p>
    {files.length ? files.map(file => <ReviewForm key={file.id} file={file} review={reviews.find(row => row.file_id === file.id)} caseId={caseId} onChanged={onChanged} />) : <p>수리 견적서 파일을 올리면 확인 입력이 열립니다.</p>}
  </section>
}
