import { useEffect, useRef, useState } from 'react'
import { FileRow, DUPLICATE, sendChange, refresh } from './ExtraMaterial.jsx'
import CarLoader from '../../components/CarLoader.jsx'

// 동그란 ? 버튼. 설명은 다시 누르거나, 바깥을 누르거나, Esc를 누르면 닫는다.
export function Help({ label, children }) {
  const [show, setShow] = useState(false)
  const ref = useRef(null)
  useEffect(() => {
    if (!show) return undefined
    const close = e => { if (e.type === 'keydown' ? e.key === 'Escape' : !ref.current.contains(e.target)) setShow(false) }
    document.addEventListener('pointerdown', close); document.addEventListener('keydown', close)
    return () => { document.removeEventListener('pointerdown', close); document.removeEventListener('keydown', close) }
  }, [show])
  return <span className="help" ref={ref}><button type="button" aria-label={label} aria-expanded={show} onClick={() => setShow(value => !value)}>?</button>
    {show && <span className="help-text" role="status">{children}</span>}</span>
}

// 원본 주소는 다운로드 응답이라 바로 넣으면 PDF가 내려받아진다. 받아서 화면용 주소(TXT는 글자)로 바꿔 보여준다.
function Original({ file, url }) {
  const isText = /\.txt$/i.test(file.name)  // 서버가 UTF-8 TXT만 받는다
  const [src, setSrc] = useState(null)
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    let alive = true, objectUrl = ''
    setSrc(null); setFailed(false)
    fetch(url).then(response => { if (!response.ok) throw new Error(); return response.blob() })
      .then(async blob => {
        const text = isText ? await blob.text() : null
        if (!alive) return
        if (isText) setSrc(text)
        else { objectUrl = URL.createObjectURL(blob); setSrc(objectUrl) }
      })
      .catch(() => { if (alive) setFailed(true) })
    return () => { alive = false; if (objectUrl) URL.revokeObjectURL(objectUrl) }
  }, [url, file.sha256])
  const box = { width: '100%', border: '1px solid var(--line)', borderRadius: 8 }
  return <div style={{ flex: '1 1 340px', minWidth: 0 }}><div style={{ display: 'flex', gap: 12, marginBottom: 8 }}><strong>원본</strong><a href={url}>원본 받기</a></div>
    {failed ? <p role="alert" className="warn">원본을 불러오지 못했습니다. ‘원본 받기’로 열어 주세요.</p>
      : src === null ? <CarLoader label="원본을 불러오는 중" />
        : /\.(png|jpe?g)$/i.test(file.name)
          ? <div style={{ ...box, maxHeight: '75vh', overflow: 'auto' }}><img src={src} alt={`${file.name} 원본`} style={{ display: 'block', width: '100%' }} /></div>
          : isText ? <pre aria-label={`${file.name} 원본`} tabIndex={0} style={{ ...box, margin: 0, padding: 12, maxHeight: '75vh', overflow: 'auto', whiteSpace: 'pre-wrap', overflowWrap: 'anywhere', background: '#fff', color: '#111' }}>{src}</pre>
            // PDF 보기의 목차 창을 끄고 너비에 맞춘다. 좁은 화면에서는 110vw로 낮춰 아래 입력칸이 빨리 보이게 한다.
            : <iframe src={`${src}#navpanes=0&view=FitH`} title={`${file.name} 원본`} style={{ ...box, height: 'min(75vh, 110vw)' }} />}
  </div>
}

function ReviewForm({ file, review, caseId, onChanged, onDirty }) {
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
  // 입력칸 값(글자)과 저장된 값(숫자)을 같은 모양으로 맞춰 비교한다
  const shape = (d, t, rows) => JSON.stringify([d, String(t), rows.map(row => [row.name, String(row.amount)])])
  const dirty = shape(date, total, items) !== shape(review?.estimate_date || '', review?.document_total ?? '', review?.items || [])
  useEffect(() => { onDirty(file.id, dirty); return () => onDirty(file.id, false) }, [dirty])
  const readable = /\.(pdf|png|jpe?g)$/i.test(file.name)
  const readByAi = async () => {
    if (!window.confirm('견적서 원본이 OpenAI로 전송됩니다. 원본에 있는 이름·차량번호·전화번호도 함께 전송됩니다.\n읽은 값으로 아래 입력칸이 바뀝니다. 계속할까요?')) return
    setReading(true); setError('')
    try {
      const response = await fetch(`/api/cases/${caseId}/estimates/${file.id}/ai-read`, { method: 'POST' })
      const draft = await response.json().catch(() => ({}))
      if (!response.ok) throw new Error(draft.detail || 'AI가 견적서를 읽지 못했습니다.')
      if (!draft.items?.length) throw new Error('견적 항목을 읽지 못했습니다. 원본을 보며 직접 입력해 주세요.')
      // 취소하면 올린 파일을 지운다. 이미 '확인'한 견적서는 지우지 않고 입력칸만 그대로 둔다.
      if (draft.duplicate && !window.confirm(`${DUPLICATE}. 중복 등록하시겠습니까?\n(파일: ${file.name})`)) {
        if (!confirmed) {
          await sendChange(`/api/cases/${caseId}/files/${file.id}`, { method: 'DELETE' }, '삭제하지 못했습니다.')
          await refresh(onChanged)
        }
        return
      }
      setDate(draft.estimate_date); setTotal(draft.document_total ?? ''); setItems(draft.items); setAiFilled(true)
    } catch (cause) { setError(cause.message) } finally { setReading(false) }
  }
  const sum = items.reduce((acc, row) => acc + (Number(row.amount) || 0), 0)
  const gap = total === '' ? null : Number(total) - sum
  const change = (index, key, value) => setItems(current => current.map((row, i) => i === index ? { ...row, [key]: value } : row))
  const askRef = useRef(null)  // window.confirm은 버튼을 '네/아니오'로 바꿀 수 없다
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
  const lead = aiFilled ? 'AI가 읽은 결과입니다.' : !manual ? '새 견적서입니다.' : readable ? '‘AI 스캔’을 누르거나 직접 입력해 주세요.' : '직접 입력해 주세요.'
  const blank = { margin: 0 }
  // 접어도 입력값은 이 컴포넌트에 남는다. 이름을 다시 누르기 전까지 열린 채로 둔다.
  const [open, setOpen] = useState(false)
  const boxRef = useRef(null)
  useEffect(() => { if (open) boxRef.current.scrollIntoView({ behavior: 'smooth', block: 'start' }) }, [open])
  return <div className="estimate-review" ref={boxRef}>
    <button type="button" className="estimate-head" aria-expanded={open} onClick={() => setOpen(value => !value)}><span aria-hidden="true">{open ? '▾' : '▸'}</span><strong>{file.title || file.name}</strong><span className="badge">{confirmed ? '사용자 확인' : '확인 전'}</span></button>
    {open && <div className="estimate-body">
    <Original file={file} url={`/api/cases/${caseId}/files/${file.id}`} />
    <div style={{ flex: '1 1 340px', minWidth: 0, display: 'grid', gap: 16 }}>
    {(!confirmed || aiFilled) && <div role="status" style={{ lineHeight: 1.6, wordBreak: 'keep-all' }}><p className="warn" style={blank}>{lead} 원본과 비교한 뒤<br />‘확인’을 눌러야 계산표·사고 경위 맵에 반영됩니다.</p>
      <p className="sub" style={{ margin: '4px 0 0' }}>견적일에 접수일·사고일이 들어갈 수 있으니 합계·항목과 함께 살펴 주세요.</p></div>}
    {readable && <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 12 }}><button className="pick cmbtn" type="button" style={blank} onClick={readByAi} disabled={reading || busy}>{reading ? 'AI 스캔 중…' : 'AI 스캔'}</button><span className="sub">사진은 글자가 똑바로 서 있어야 정확합니다.</span></div>}
    <div className="estimate-meta" style={blank}><label>견적일<input type="date" value={date} onChange={e => setDate(e.target.value)} /></label>
      <label>문서 합계(원)<input type="number" min="0" value={total} onChange={e => setTotal(e.target.value)} placeholder="원본에 없으면 비워두기" /><span className="sub">{total === '' ? '' : `${Number(total).toLocaleString()}원`}</span></label></div>
    <div style={{ display: 'grid', gap: 8 }}><strong>수리 항목·금액</strong>
      {items.map((row, index) => <div className="estimate-row" style={blank} key={index}>
        <input aria-label={`견적 항목 ${index + 1}`} value={row.name} onChange={e => change(index, 'name', e.target.value)} placeholder="항목명" />
        <input aria-label={`견적 금액 ${index + 1}`} type="number" min="0" value={row.amount} onChange={e => change(index, 'amount', e.target.value)} placeholder="금액(원)" />
        <button className="text-button" type="button" onClick={() => setItems(current => current.filter((_, i) => i !== index))}>삭제</button></div>)}
    </div>
    {items.length > 0 && <p className={gap ? 'warn' : 'sub'} style={blank}>항목 합계 {sum.toLocaleString()}원{gap !== null && ` · 문서 합계 ${Number(total).toLocaleString()}원 · ${gap ? `${Math.abs(gap).toLocaleString()}원 차이` : '차이 없음'}`}</p>}
    <div style={{ display: 'flex', justifyContent: 'space-between', gap: 12 }}>
      <button className="pick cmbtn" type="button" style={blank} onClick={() => setItems(current => [...current, { name: '', amount: '' }])} disabled={items.length >= 50}>항목 추가</button>
      <button className="solid-button" type="button" style={{ margin: 0, minWidth: 120, ...(confirmed ? { background: '#c62828', color: '#fff' } : {}) }} onClick={() => askRef.current.showModal()} disabled={busy || !items.length || items.some(row => !row.name.trim() || row.amount === '')}>{busy ? '저장 중…' : confirmed ? '수정' : '확인'}</button>
    </div>
    <dialog ref={askRef} aria-labelledby={`ask-${file.id}`} style={{ margin: 'auto', padding: 24, border: '1px solid var(--line)', borderRadius: 12, maxWidth: 'calc(100vw - 32px)', wordBreak: 'keep-all', textAlign: 'center' }}>
      <p id={`ask-${file.id}`} style={{ margin: '0 0 20px' }}><strong>모든 내용이 일치하는지 확인 하셨습니까?</strong></p>
      <div style={{ display: 'flex', justifyContent: 'center', gap: 12 }}>
        <button className="solid-button" type="button" style={{ margin: 0, minWidth: 88 }} onClick={() => { askRef.current.close(); save() }}>네</button>
        <button className="pick cmbtn" type="button" style={{ margin: 0, minWidth: 88 }} onClick={() => askRef.current.close()}>아니오</button>
      </div>
    </dialog>
    {error && <p role="alert" className="warn" style={blank}>{error}</p>}
    </div>
    </div>}
  </div>
}

// 파일 이름 맨 앞 번호(1_, 2_ …)로 정렬한다. 번호가 없는 파일은 맨 뒤에 둔다.
const leadNumber = file => { const match = /^\d+/.exec(file.name); return match ? Number(match[0]) : Infinity }

export default function EstimateReview({ row, reviews, caseId, onChanged, focusKey = 0, onDirtyChange, onSaved }) {
  const files = row?.files || []
  const ref = useRef(null)
  const dirtyIds = useRef(new Set())  // 견적서가 여러 건이면 하나라도 안 저장했는지 모은다
  const onDirty = (id, value) => { dirtyIds.current[value ? 'add' : 'delete'](id); onDirtyChange?.(dirtyIds.current.size > 0) }
  const [flash, setFlash] = useState(false)
  useEffect(() => { // 견적서를 올리거나 교체한 직후 확인 입력칸으로 이동해 잠깐 강조한다
    if (!focusKey) return undefined
    ref.current?.scrollIntoView?.({ behavior: 'smooth', block: 'center' })
    setFlash(true)
    const timer = setTimeout(() => setFlash(false), 2500)
    return () => clearTimeout(timer)
  }, [focusKey])
  const confirmedIds = reviews.filter(r => r.confirmed_at).map(r => r.file_id)
  return <section ref={ref} className="card" style={flash ? { outline: '3px solid #f5a623', transition: 'outline-color .4s' } : undefined}>
    <h2>견적서 확인</h2>
    {row && <FileRow name={row.name} head={<><strong>{row.name}</strong><Help label={`${row.name} 설명`}>{row.fact} 확인 · {row.reason}</Help></>}
      headers={() => ({ 'X-Evidence-Code': 'E16' })} files={row.files} caseId={caseId} fileBase={`/api/cases/${caseId}/files`} onChanged={onChanged} confirmedFileIds={confirmedIds} onSaved={onSaved} />}
    <p className="sub">파일을 올린 뒤 파일 이름을 누르고 원본의 항목과 금액을 확인해 주세요. 확인한 최신 견적서 한 건만 분석 결과의 계산표에 반영됩니다.</p>
    {files.length ? [...files].sort((a, b) => leadNumber(a) - leadNumber(b)).map(file => <ReviewForm key={file.id} file={file} review={reviews.find(row => row.file_id === file.id)} caseId={caseId} onChanged={onChanged} onDirty={onDirty} />) : <p>수리 견적서 파일을 올리면 여기에 목록이 생깁니다.</p>}
  </section>
}
