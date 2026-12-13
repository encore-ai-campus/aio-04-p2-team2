import { useEffect, useRef, useState } from 'react'
import { FileRow, DUPLICATE, sendChange, refresh } from './ExtraMaterial.jsx'
import CarLoader from '../../components/CarLoader.jsx'
import { FieldError, FoldIcon, HelpIcon, confirmDialog } from '../../components/ui.jsx'
import { SEND_NOTICE, fillFromAi } from '../../components/aiFill.js'
import { AiOff, useAiStatus } from '../../components/aiStatus.jsx'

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
  return <span className="help" ref={ref}><button type="button" aria-label={label} aria-expanded={show} onClick={() => setShow(value => !value)}><HelpIcon /></button>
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
          : isText ? <pre aria-label={`${file.name} 원본`} tabIndex={0} style={{ ...box, margin: 0, padding: 12, maxHeight: '75vh', overflow: 'auto', whiteSpace: 'pre-wrap', overflowWrap: 'anywhere', background: 'var(--surface)', color: 'var(--ink)' }}>{src}</pre>
            // PDF 보기의 목차 창을 끄고 너비에 맞춘다. 좁은 화면에서는 110vw로 낮춰 아래 입력칸이 빨리 보이게 한다.
            : <iframe src={`${src}#navpanes=0&view=FitH`} title={`${file.name} 원본`} style={{ ...box, height: 'min(75vh, 110vw)' }} />}
  </div>
}

// 금액 칸: 보고만 있을 때는 1,234,000처럼 쉼표를 넣어 보여 주고, 눌러서 고칠 때는 숫자만 보여 준다(저장 값은 숫자 그대로)
function MoneyInput({ value, onChange, ...rest }) {
  const [editing, setEditing] = useState(false)
  const raw = value === null || value === undefined ? '' : String(value)
  const shown = editing || raw === '' || Number.isNaN(Number(raw)) ? raw : Number(raw).toLocaleString()
  return <input {...rest} type="text" inputMode="numeric" value={shown} onFocus={() => setEditing(true)} onBlur={() => setEditing(false)}
    onChange={e => onChange(e.target.value.replace(/[^\d]/g, ''))} />
}

function ReviewForm({ file, review, caseId, onChanged, onDirty }) {
  const [date, setDate] = useState(review?.estimate_date || '')
  const [total, setTotal] = useState(review?.document_total ?? '')
  const [items, setItems] = useState(review?.items || [])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [reading, setReading] = useState(false)
  const [aiFilled, setAiFilled] = useState(false)
  const [fillNote, setFillNote] = useState(null)  // AI로 채운 결과 안내(사고 내용 '서류로 채우기'와 같은 규칙)
  useEffect(() => {
    setDate(review?.estimate_date || '')
    setTotal(review?.document_total ?? '')
    setItems(review?.items || [])
    setAiFilled(false); setFillNote(null)
  }, [review?.updated_at, file.sha256])
  // 입력칸 값(글자)과 저장된 값(숫자)을 같은 모양으로 맞춰 비교한다
  const shape = (d, t, rows) => JSON.stringify([d, String(t), rows.map(row => [row.name, String(row.amount)])])
  const dirty = shape(date, total, items) !== shape(review?.estimate_date || '', review?.document_total ?? '', review?.items || [])
  useEffect(() => { onDirty(file.id, dirty); return () => onDirty(file.id, false) }, [dirty])
  const readable = /\.(pdf|png|jpe?g)$/i.test(file.name)
  const readByAi = async () => {
    setReading(true); setError(''); setFillNote(null)
    try {
      const response = await fetch(`/api/cases/${caseId}/estimates/${file.id}/ai-read`, { method: 'POST' })
      const draft = await response.json().catch(() => ({}))
      if (!response.ok) throw new Error(draft.detail || 'AI가 견적서를 읽지 못했습니다.')
      if (!draft.items?.length) throw new Error('항목을 읽지 못했습니다. 직접 입력해 주세요.')
      // 취소하면 올린 파일을 지운다. 이미 '확인'한 견적서는 지우지 않고 입력칸만 그대로 둔다.
      if (draft.duplicate && !await confirmDialog({ title: `'${file.name}' 파일을 한 번 더 올릴까요?`, body: `${DUPLICATE}.`, action: '중복 등록' })) {
        if (!confirmed) {
          await sendChange(`/api/cases/${caseId}/files/${file.id}`, { method: 'DELETE' }, '삭제하지 못했습니다.')
          await refresh(onChanged)
        }
        return
      }
      // 공통 규칙(aiFill.js): 빈 칸은 채우고, 다르면 바꿀 항목을 고르고, 같으면 그대로 둔다
      const won = value => `${Number(value).toLocaleString()}원`
      // 수리 항목은 항목명으로 짝지어 줄마다 비교한다(같은 이름이 여러 줄이면 나온 순서대로 짝짓는다).
      // 금액이 다른 줄과 AI만 읽은 줄은 체크박스 창에서 고르고, AI가 읽지 못한 기존 줄은 그대로 둔다.
      const rowFields = [], used = new Set()
      // 이름은 띄어쓰기·괄호·기호를 빼고 비교한다('앞 범퍼 교체' = '(앞)범퍼교체'). 화면과 저장 값은 그대로 둔다.
      const nameKey = row => String(row.name ?? '').normalize('NFC').replace(/[\s()[\]{}<>·•・,.\-_/~]/gu, '')
      if (items.length) {
        draft.items.forEach((row, n) => {
          const index = items.findIndex((old, i) => !used.has(i) && nameKey(old) === nameKey(row))
          if (index >= 0) {
            used.add(index)
            rowFields.push({ key: `row-${index}`, label: `${String(items[index].name).trim()} 금액`, group: '수리 항목', now: items[index].amount, next: row.amount,
              same: (a, b) => String(a) === String(b), show: won, index })
          } else {
            rowFields.push({ key: `add-${n}`, label: `${String(row.name).trim()}(추가)`, now: '없음', next: row.amount, same: () => false,
              show: value => (value === '없음' ? '없음' : won(value)), row })
          }
        })
      }
      const missingRows = items.filter((_, i) => !used.has(i))
      const missing = missingRows.length
      // 파일에 없는 입력 항목(직접 추가한 줄 등)도 창에 보여 준다. 기본은 체크 해제 = 그대로 두기, 체크하면 지운다.
      if (draft.items.length) items.forEach((row, i) => {
        if (!used.has(i)) rowFields.push({ key: `del-${i}`, label: `${String(row.name).trim() || '이름 없음'}(파일에 없음)`, now: row.amount, next: '삭제',
          same: () => false, show: value => (value === '삭제' ? '삭제' : won(value)), remove: i, checked: false })
      })
      // [모두 바꾸기] 때 지워질 입력 항목 이름(3개 넘으면 '외 n개')
      const gone = missingRows.map(row => String(row.name).trim() || '이름 없음')
      const goneText = gone.length > 3 ? `${gone.slice(0, 3).join(', ')} 외 ${gone.length - 3}개` : gone.join(', ')
      const setters = { date: setDate, total: setTotal, items: setItems }
      const result = await fillFromAi([
        { key: 'date', label: '견적일', now: date, next: draft.estimate_date || '' },
        { key: 'total', label: '문서 합계', now: total, next: draft.document_total ?? '', same: (a, b) => String(a) === String(b), show: won },
        // 입력한 항목이 하나도 없을 때만 목록을 통째로 채운다
        ...(items.length ? rowFields : [{ key: 'items', label: '수리 항목', now: items, next: draft.items,
          show: rows => `${rows.length}개 · 합계 ${won(rows.reduce((acc, row) => acc + (Number(row.amount) || 0), 0))}` }]),
      ], list => {
        list.filter(field => setters[field.key]).forEach(field => setters[field.key](field.next))
        // 수리 항목 줄은 한 번에 고친다(금액 바꾸기 → 지우기 → 추가 순서라 줄 번호가 어긋나지 않는다)
        const rows = list.filter(field => !setters[field.key])
        if (rows.length) setItems(current => [
          ...current.map((row, i) => { const hit = rows.find(field => field.index === i); return hit ? { ...row, amount: hit.next } : row })
            .filter((_, i) => !rows.some(field => field.remove === i)),
          ...rows.filter(field => field.row).map(field => ({ name: field.row.name, amount: field.row.amount })),
        ])
      }, {
        // [모두 바꾸기]: 견적일·합계와 함께 수리 항목은 목록 전체를 파일에서 읽은 목록으로 바꾼다
        everything: items.length ? {
          note: `[모두 바꾸기]: 수리 항목을 파일 목록 ${draft.items.length}개로 교체${missing ? ` · ${goneText} 삭제` : ''}`,
          apply: () => {
            if (draft.estimate_date) setDate(draft.estimate_date)
            if (draft.document_total !== null && draft.document_total !== undefined && draft.document_total !== '') setTotal(draft.document_total)
            setItems(draft.items.map(row => ({ name: row.name, amount: row.amount })))
          },
          summary: [
            date && draft.estimate_date && date !== draft.estimate_date && '견적일',
            total !== '' && draft.document_total != null && String(total) !== String(draft.document_total) && '문서 합계',
            `수리 항목 전체(${items.length}개 → ${draft.items.length}개${missing ? ` · ${goneText} 삭제` : ''})`,
          ].filter(Boolean).join(', '),
        } : {},
      })
      setFillNote(result.lines)
      if (result.changed) setAiFilled(true)
    } catch (cause) { setError(cause.message) } finally { setReading(false) }
  }
  const sum = items.reduce((acc, row) => acc + (Number(row.amount) || 0), 0)
  const gap = total === '' ? null : Number(total) - sum
  const ai = useAiStatus()
  const [rowErrors, setRowErrors] = useState(null)  // 저장을 눌렀을 때 비어 있던 칸
  const change = (index, key, value) => { setRowErrors(null); setItems(current => current.map((row, i) => i === index ? { ...row, [key]: value } : row)) }
  const errorId = `estimate-${file.id}-error`
  const checkRows = () => {
    if (!items.length) { setRowErrors({ message: '수리 항목을 하나 이상 넣어 주세요.' }); return false }
    const empty = items.map(row => ({ name: !row.name.trim(), amount: row.amount === '' }))
    const count = empty.filter(row => row.name || row.amount).length
    if (!count) return true
    setRowErrors({ rows: empty, message: `항목명이나 금액이 빈 줄이 ${count}개 있습니다. 채우거나 [삭제]해 주세요.` })
    return false
  }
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
  const lead = aiFilled ? 'AI가 읽은 결과입니다.' : !manual ? '새 견적서입니다.' : readable ? '‘AI로 채우기’를 누르거나 직접 입력해 주세요.' : '직접 입력해 주세요.'
  const blank = { margin: 0 }
  // 접어도 입력값은 이 컴포넌트에 남는다. 이름을 다시 누르기 전까지 열린 채로 둔다.
  const [open, setOpen] = useState(false)
  const boxRef = useRef(null)
  useEffect(() => { if (open) boxRef.current.scrollIntoView({ behavior: 'smooth', block: 'start' }) }, [open])
  return <div className="estimate-review" ref={boxRef}>
    <button type="button" className="estimate-head" aria-expanded={open} onClick={() => setOpen(value => !value)}><FoldIcon open={open} /><strong>{file.title || file.name}</strong><span className={confirmed ? 'badge conf' : 'badge'}>{confirmed ? '확인됨' : '확인 필요'}</span></button>
    {open && <div className="estimate-body">
    <Original file={file} url={`/api/cases/${caseId}/files/${file.id}`} />
    <div style={{ flex: '1 1 340px', minWidth: 0, display: 'grid', gap: 16 }}>
    {(!confirmed || aiFilled) && <div role="status" style={{ lineHeight: 1.6, wordBreak: 'keep-all' }}><p className="warn" style={blank}>{lead} 원본과 비교하고 ‘확인’을 눌러야 반영됩니다.</p>
      <p className="sub" style={{ margin: '4px 0 0' }}>견적일에 접수일·사고일이 들어갔는지도 살펴 주세요.</p></div>}
    {readable && <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 12 }}><button className="cmbtn" type="button" style={blank} onClick={readByAi} disabled={reading || busy || !ai?.ready}>{reading ? 'AI로 읽는 중…' : 'AI로 채우기'}</button>{ai?.ready ? <span className="sub">사진은 글자가 똑바로 서 있어야 정확합니다.</span> : <AiOff status={ai} />}</div>}
    {readable && ai?.ready && <p className="sub send-notice" role="note" style={blank}>{SEND_NOTICE}</p>}
    {fillNote?.length > 0 && <div className="fill-result" role="status">{fillNote.map(line => <p key={line}>{line}</p>)}</div>}
    <div className="estimate-meta" style={blank}><label>견적일<input type="date" value={date} onChange={e => setDate(e.target.value)} /></label>
      <label>문서 합계(원)<MoneyInput value={total} onChange={setTotal} placeholder="원본에 없으면 비워두기" /></label></div>
    <div style={{ display: 'grid', gap: 8 }}><strong>수리 항목·금액</strong>
      {items.map((row, index) => <div className="estimate-row" style={blank} key={index}>
        <input aria-label={`견적 항목 ${index + 1}`} aria-invalid={rowErrors?.rows?.[index]?.name || undefined} aria-describedby={rowErrors?.rows?.[index]?.name ? errorId : undefined} value={row.name} onChange={e => change(index, 'name', e.target.value)} placeholder="항목명" />
        <MoneyInput aria-label={`견적 금액 ${index + 1}`} aria-invalid={rowErrors?.rows?.[index]?.amount || undefined} aria-describedby={rowErrors?.rows?.[index]?.amount ? errorId : undefined} value={row.amount} onChange={value => change(index, 'amount', value)} placeholder="금액(원)" />
        <button className="btn-danger btn-sm" type="button" aria-label={`견적 항목 ${index + 1} 삭제`} onClick={() => { setRowErrors(null); setItems(current => current.filter((_, i) => i !== index)) }}>삭제</button></div>)}
    </div>
    {items.length > 0 && <p className={gap ? 'warn' : 'sub'} style={blank}>항목 합계 {sum.toLocaleString()}원{gap !== null && ` · 문서 합계 ${Number(total).toLocaleString()}원 · ${gap ? `${Math.abs(gap).toLocaleString()}원 차이` : '차이 없음'}`}</p>}
    <div style={{ display: 'flex', justifyContent: 'space-between', gap: 12 }}>
      <button className="cmbtn" type="button" style={blank} onClick={() => { setRowErrors(null); setItems(current => [...current, { name: '', amount: '' }]) }} disabled={items.length >= 50}>항목 추가</button>{items.length >= 50 && <span className="need-hint">항목은 50개까지 넣을 수 있습니다.</span>}
      <button className={confirmed ? 'cmbtn' : 'solid-button'} type="button" style={{ margin: 0, minWidth: 120 }} onClick={async () => { if (!checkRows()) return; if (await confirmDialog({ title: confirmed ? '고친 견적 내용을 저장할까요?' : '견적서 내용을 확인 완료로 저장할까요?', body: '원본과 날짜·합계·항목이 맞는지 확인하세요. 저장하면 계산표와 맵에 반영됩니다.', action: confirmed ? '수정 저장' : '확인' })) save() }} disabled={busy}>{busy ? '저장 중…' : confirmed ? '수정 저장' : '확인'}</button>
    </div>
    <FieldError id={errorId}>{rowErrors?.message}</FieldError>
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
  return <section ref={ref} className="card" style={flash ? { outline: '3px solid var(--focus)', transition: 'outline-color .4s' } : undefined}>
    <h2>견적서 확인</h2>
    {row && <FileRow name={row.name} head={<><strong>{row.name}</strong><Help label={`${row.name} 설명`}>{row.fact} 확인 · {row.reason}</Help></>}
      headers={() => ({ 'X-Evidence-Code': 'E16' })} files={row.files} caseId={caseId} fileBase={`/api/cases/${caseId}/files`} onChanged={onChanged} confirmedFileIds={confirmedIds} onSaved={onSaved} />}
    <p className="sub">파일 이름을 눌러 항목·금액을 확인하세요. 확인한 최신 견적서 1건만 계산표에 반영됩니다.</p>
    {files.length ? [...files].sort((a, b) => leadNumber(a) - leadNumber(b)).map(file => <ReviewForm key={file.id} file={file} review={reviews.find(row => row.file_id === file.id)} caseId={caseId} onChanged={onChanged} onDirty={onDirty} />) : <p>견적서를 올리면 여기에 보입니다.</p>}
  </section>
}
