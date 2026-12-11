import { useEffect, useRef, useState } from 'react'
import CaseInfoFields from './CaseInfoFields.jsx'
import { FieldError } from '../../../components/ui.jsx'

const DOCUMENT_LABELS = {
  statement: '사고경위서',
  insurance_receipt: '보험사 사고접수 내역',
  police_confirmation: '교통사고사실확인원',
  unknown: '문서 종류 확인 필요'
}
const FIELD_LABELS = {
  accident_date: '사고일',
  place: '사고 장소',
  statement_time: '사고 시각',
  video_time: '영상 시계 시각',
  photo_date: '현장 사진 촬영일',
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
  throw new Error('문서를 읽지 못했습니다. 서버를 확인하거나 내용을 직접 입력해 주세요.')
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
      if (!values.has(normalized)) values.set(normalized, { value, sources: new Set() })
      values.get(normalized).sources.add(document.filename || '입력한 사고 경위')
    }
    return { key, label, choices: [...values.values()] }
  })
}

export default function CaseInputScreen({ item, view, form, setForm, onSubmit, busy }) {
  const caseId = item.id
  const [files, setFiles] = useState([])
  const [documents, setDocuments] = useState([])
  const [extracting, setExtracting] = useState(false)
  const [nothingToRead, setNothingToRead] = useState(false)
  const [error, setError] = useState('')
  const [note, setNote] = useState('')
  const fileInput = useRef(null)
  const pendingExtraction = useRef(null)
  useEffect(() => () => pendingExtraction.current?.abort(), [])
  const update = (key, value) => { if (key === 'statement') setNothingToRead(false); setForm(current => ({ ...current, [key]: value })) }
  const comparisons = groupDraftFields(documents).flatMap(field => {
    const current = comparable(form[field.key])
    const choices = field.choices.filter(choice => comparable(choice.value) !== current)
    if (!choices.length || (!current && choices.length < 2)) return []
    return [{ ...field, current: form[field.key], choices }]
  })
  const uploadedDocuments = documents.filter(document => document.filename)
  const extract = async () => {
    if (!(files.length || form.statement.trim())) { setNothingToRead(true); return }
    setNothingToRead(false)
    if (files.length > 6 || files.some(file => file.size > 10 * 1024 * 1024)) {
      setError('문서는 한 번에 6개, 파일 하나당 10MB까지 선택할 수 있습니다.')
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
      setForm(current => {
        const next = { ...current }
        for (const { key, choices } of fields) {
          if (!comparable(current[key]) && choices.length === 1) next[key] = choices[0].value
        }
        return next
      })
      setNote(note || (fields.some(field => field.choices.length)
        ? 'AI가 읽은 값을 확인한 뒤 사고 내용을 저장해 주세요.'
        : '비교하거나 채울 수 있는 정보를 찾지 못했습니다.'))
    } catch (cause) {
      if (!controller.signal.aborted) setError(cause.message)
    } finally {
      if (!controller.signal.aborted) setExtracting(false)
    }
  }
  return <form aria-label="사건 정보 수정" onSubmit={onSubmit} className="created-form case-info-edit-form">
        <CaseInfoFields item={item} view={view} form={form} onUpdate={update} disabled={busy || extracting} />
        <div className="wide" style={{ display: 'grid', gap: 8 }}><span style={{ fontWeight: 600 }}>사고 관련 서류</span>
          <div className="file-pick">
            <label className="btn-secondary">파일 선택<input ref={fileInput} type="file" accept="application/pdf,image/png,image/jpeg,text/plain,.pdf,.png,.jpg,.jpeg,.txt" multiple disabled={busy || extracting} onChange={e => {
              setFiles(Array.from(e.target.files || [])); setDocuments([]); setError(''); setNote(''); setNothingToRead(false)
            }} /></label>
            <span className="file-pick-names">{files.length ? files.map(file => file.name).join(', ') : 'PDF·PNG·JPG·UTF-8 TXT · 6개까지, 개당 10MB'}</span>
            <button type="button" className="cmbtn" style={{ marginLeft: 'auto' }} onClick={extract} aria-describedby={nothingToRead ? 'extract-error' : undefined} disabled={busy || extracting}>{extracting ? '서류 읽는 중…' : 'AI로 채우기'}</button>
          </div>
          <FieldError id="extract-error">{nothingToRead && '서류 파일을 고르거나 사고 경위를 먼저 적어 주세요.'}</FieldError>
        </div>
        {uploadedDocuments.length > 0 && <ul className="wide" aria-label="서류별 분석 결과" aria-live="polite">
          {uploadedDocuments.map((document, index) => <li key={index}>{document.filename} · {document.error || DOCUMENT_LABELS[document.document_type] || DOCUMENT_LABELS.unknown}</li>)}
        </ul>}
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
        {note && <p className="wide sub" role="status">{note}</p>}
        <div className="wide form-actions" style={{ marginTop: 0 }}><button className="solid-button" disabled={busy || extracting}>{busy ? '저장 중…' : '사고 내용 저장'}</button></div>
    </form>
}
