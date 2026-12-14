import { useEffect, useRef, useState } from 'react'
import CaseInfoFields from './CaseInfoFields.jsx'
import { AiOff, useAiStatus } from '../../../components/aiStatus.jsx'
import { FileRow, UploadIcon, fileMeta } from '../../../components/ui.jsx'
import { SEND_NOTICE, fillFromAi } from '../../../components/aiFill.js'

const DOCUMENT_LABELS = {
  statement: '사고경위서',
  insurance_receipt: '보험사 사고접수 내역',
  police_confirmation: '교통사고사실확인원',
  unknown: '문서 종류 확인 필요'
}
const FIELD_LABELS = {
  accident_date: '사고일',
  place: '사고 장소',
  accident_time: '사고 발생 시각',
  statement: '사고 경위'
}

async function requestDraft(caseId, endpoint, body, signal) {
  const response = await fetch(`/api/cases/${caseId}/ai/${endpoint}`, {
    method: 'POST', body, signal
  })
  if ((response.headers.get('content-type') || '').includes('application/json')) {
    const result = await response.json()
    if (response.ok) return result
    if (typeof result.detail === 'string') throw new Error(result.detail)
  }
  throw new Error('문서를 읽지 못했습니다. 직접 입력해 주세요.')
}

function comparable(value) {
  return (value ?? '').normalize('NFC').trim().replace(/\s+/gu, ' ')
}

function groupDraftFields(documents) {
  const statements = documents.filter(document => document.document_type === 'statement' && document.input?.statement)
  return Object.entries(FIELD_LABELS).map(([key, label]) => {
    const sources = key === 'statement' && statements.length ? statements : documents
    const values = new Map()
    for (const document of sources) {
      const value = document.input?.[key]
      const normalized = comparable(value)
      if (!normalized) continue
      if (!values.has(normalized)) values.set(normalized, { value, sources: new Set(), quotes: new Set() })
      values.get(normalized).sources.add(document.filename || '입력한 사고 경위')
      if (key === 'accident_time' && document.quotes?.[key]) values.get(normalized).quotes.add(document.quotes[key])
    }
    return { key, label, choices: [...values.values()] }
  })
}

export default function CaseInputScreen({ item, view, form, setForm, onSubmit, busy }) {
  const caseId = item.id
  const [files, setFiles] = useState([])
  const [documents, setDocuments] = useState([])
  const [extracting, setExtracting] = useState(false)
  const [error, setError] = useState('')
  const [note, setNote] = useState('')
  const fileInput = useRef(null)
  const pendingExtraction = useRef(null)
  useEffect(() => () => pendingExtraction.current?.abort(), [])
  const update = (key, value) => setForm(current => ({ ...current, [key]: value }))
  const comparisons = groupDraftFields(documents).flatMap(field => {
    const current = comparable(form[field.key])
    const choices = field.choices.filter(choice => comparable(choice.value) !== current)
    if (!choices.length || (!current && choices.length < 2 && field.key !== 'accident_time')) return []
    return [{ ...field, current: form[field.key], choices }]
  })
  const uploadedDocuments = documents.filter(document => document.filename)
  const ai = useAiStatus()
  const [dropOver, setDropOver] = useState(false)
  const addFiles = list => {
    const picked = Array.from(list || [])
    if (!picked.length) return
    setFiles(current => [...current, ...picked.filter(file => !current.some(old => old.name === file.name && old.size === file.size))])
    setDocuments([]); setError(''); setNote('')
  }
  const extract = async () => {
    if (!files.length || !ai?.ready) return
    if (files.length > 6 || files.some(file => file.size > 10 * 1024 * 1024)) {
      setError('6개까지, 개당 10MB까지 고를 수 있습니다.')
      return
    }
    const controller = new AbortController()
    pendingExtraction.current = controller
    setExtracting(true); setError(''); setNote(''); setDocuments([])
    try {
      let drafts, note
      if (files.length) {
        drafts = await Promise.all(files.map(async file => {
          try {
            return { ...await requestDraft(caseId, 'document-draft', file, controller.signal), filename: file.name }
          } catch (cause) {
            return { filename: file.name, error: cause.message }
          }
        }))
        if (controller.signal.aborted) return
        if (!drafts.some(document => document.error)) {
          setFiles([])
          if (fileInput.current) fileInput.current.value = ''
        }
      } else {
        const result = await requestDraft(caseId, 'statement-draft', form.statement, controller.signal)
        if (controller.signal.aborted) return
        drafts = [{ ...result, document_type: 'statement' }]
        note = result.note
      }
      const fields = groupDraftFields(drafts)
      setDocuments(drafts)
      // 빈 칸의 단일 값은 채우고, 기존 값과 다른 값이나 서류별로 갈린 값은 한 창에서 고른다.
      const short = value => { const text = String(value ?? '').replace(/\s+/g, ' ').trim(); return text.length > 36 ? `${text.slice(0, 36)}…` : text }
      const split = fields.filter(field => field.choices.length > 1 || (field.key === 'accident_time'
        && field.choices.some(choice => comparable(choice.value) !== comparable(form[field.key]))))
        .map(({ key, label, choices }) => ({ key, label, now: form[key], show: short,
          choices: choices.map(choice => ({ value: choice.value,
            label: `${short(choice.value)} · ${[...choice.sources].join(', ')}` })) }))
      const result = await fillFromAi(
        fields.filter(field => field.choices.length === 1 && field.key !== 'accident_time').map(({ key, label, choices }) => ({ key, label, now: form[key], next: choices[0].value, show: short,
          has: value => Boolean(comparable(value)), same: (a, b) => comparable(a) === comparable(b) })),
        list => setForm(current => {
          const changes = Object.fromEntries(list.map(field => [field.key, field.next]))
          return { ...current, ...changes }
        }),
        { split, showEverything: false, cancelled: () => controller.signal.aborted, done: '확인한 뒤 [사고 내용 저장]을 눌러 주세요.' })
      if (!result) return
      setNote(note || (result.lines.length ? result.lines : '비교하거나 채울 수 있는 정보를 찾지 못했습니다.'))
    } catch (cause) {
      if (!controller.signal.aborted) setError(cause.message)
    } finally {
      if (!controller.signal.aborted) setExtracting(false)
    }
  }
  return <form aria-label="사건 정보 수정" onSubmit={onSubmit} className="created-form case-info-edit-form">
        <section className="wide draft-upload" aria-labelledby="draft-upload-title">
          <div className="draft-upload-head"><h3 id="draft-upload-title">서류로 채우기</h3>
            <button type="button" className="cmbtn btn-sm" onClick={extract} aria-describedby="draft-upload-state" disabled={busy || extracting || !files.length || !ai?.ready}>{extracting ? '서류 읽는 중…' : 'AI로 채우기'}</button></div>
          <p className="sub">경위서·사고접수 내역 등을 읽어 빈 칸을 채웁니다. 파일은 저장되지 않습니다.</p>
          <div className={`drop-box${dropOver ? ' over' : ''}`}
            onDragOver={event => { event.preventDefault(); setDropOver(true) }}
            onDragLeave={event => { if (!event.currentTarget.contains(event.relatedTarget)) setDropOver(false) }}
            onDrop={event => { event.preventDefault(); setDropOver(false); if (!busy && !extracting) addFiles(event.dataTransfer.files) }}>
            {files.length > 0 && <ul className="file-list" aria-label="읽을 서류">{files.map((file, index) => <FileRow key={`${file.name}-${index}`} name={file.name}
              meta={fileMeta(file)} busy={busy || extracting} removeLabel={`${file.name} 빼기`} onDismiss={() => setFiles(current => current.filter((_, i) => i !== index))} />)}</ul>}
            <input ref={fileInput} type="file" hidden accept="application/pdf,image/png,image/jpeg,text/plain,.pdf,.png,.jpg,.jpeg,.txt" multiple disabled={busy || extracting} onChange={e => { addFiles(e.target.files); e.target.value = '' }} />
            <button type="button" className="drop-hint" disabled={busy || extracting} onClick={() => fileInput.current?.click()}><UploadIcon size={16} />파일을 끌어다 놓거나 <b>파일 선택</b></button>
          </div>
          <p className="sub draft-upload-limit" id="draft-upload-state">PDF·PNG·JPG·TXT · 6개까지, 개당 10MB{ai?.ready && !files.length ? ' · 파일을 넣으면 [AI로 채우기]가 켜집니다' : ''}</p>
          <AiOff status={ai} />
          {ai?.ready && <p className="sub send-notice" role="note">{SEND_NOTICE}</p>}
          {uploadedDocuments.length > 0 && <ul className="draft-results" aria-label="서류별 분석 결과" aria-live="polite">
            {uploadedDocuments.map((document, index) => <li key={index}>{document.filename} · {document.error || DOCUMENT_LABELS[document.document_type] || DOCUMENT_LABELS.unknown}</li>)}
        </ul>}
          {note && (Array.isArray(note)
            ? <div className="fill-result" role="status">{note.map(line => <p key={line}>{line}</p>)}</div>
            : <p className="sub" role="status">{note}</p>)}
        </section>
        <CaseInfoFields item={item} view={view} form={form} onUpdate={update} disabled={busy || extracting} />
        {comparisons.length > 0 && <aside className="wide case-draft-review" aria-label="사건 정보 비교">
          <h3 role="status">확인할 차이 {comparisons.length}개</h3>
          {comparisons.map(({ key, label, current, choices }) => (
            <div className="case-draft-difference" key={key}>
              <h4>{label} <span className="badge diff">{comparable(current) ? '다름' : '서류 간 다름'}</span></h4>
              <dl>
                <div><dt>현재 사건 정보</dt><dd>{comparable(current) ? current : '입력 전'}</dd></div>
                {choices.map(choice => (
                  <div key={choice.value}>
                    <dt>AI가 읽은 값 <span className="sub">· {[...choice.sources].join(', ')}</span></dt>
                    <dd>
                      <p>{choice.value}</p>
                      {key === 'accident_time' && [...choice.quotes].map(quote => <p className="sub" key={quote}>원문: {quote}</p>)}
                      <button type="button" className="pick cmbtn"
                        aria-label={`${[...choice.sources].join(', ')}에서 읽은 ${label} 값 사용`}
                        disabled={busy || extracting} onClick={() => update(key, choice.value)}>이 값 사용</button>
                    </dd>
                  </div>
                ))}
              </dl>
            </div>
          ))}
        </aside>}
        {error && <p className="wide warn" role="alert">{error}</p>}
        <div className="wide form-actions" style={{ marginTop: 0 }}><button className="solid-button" disabled={busy || extracting}>{busy ? '저장 중…' : '사고 내용 저장'}</button></div>
    </form>
}
