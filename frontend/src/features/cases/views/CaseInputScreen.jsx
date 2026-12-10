import { useEffect, useRef, useState } from 'react'
import CaseInfoFields from './CaseInfoFields.jsx'

const DOCUMENT_LABELS = {
  statement: '사고경위서',
  insurance_receipt: '보험사 사고접수 내역',
  police_confirmation: '교통사고사실확인원',
  unknown: '문서 종류 확인 필요'
}
const FIELD_LABELS = {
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

function mergeDrafts(documents) {
  const input = {}, conflicts = []
  const statements = documents.filter(document => document.document_type === 'statement' && document.input?.statement)
  for (const [key, label] of Object.entries(FIELD_LABELS)) {
    const sources = key === 'statement' && statements.length ? statements : documents
    const values = [...new Set(sources.map(document => document.input?.[key]).filter(Boolean))]
    if (values.length === 1) input[key] = values[0]
    if (values.length > 1) conflicts.push(label)
  }
  return { input, conflicts }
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
  const extract = async () => {
    if (files.length > 6 || files.some(file => file.size > 10 * 1024 * 1024)) {
      setError('문서는 한 번에 6개, 파일 하나당 10MB까지 선택할 수 있습니다.')
      return
    }
    const controller = new AbortController()
    pendingExtraction.current = controller
    setExtracting(true); setError(''); setNote(''); setDocuments([])
    try {
      let input, note
      if (files.length) {
        const drafts = await Promise.all(files.map(async file => {
          try {
            return { ...await requestDraft(caseId, 'document-draft', file, controller.signal), filename: file.name }
          } catch (cause) {
            return { filename: file.name, error: cause.message }
          }
        }))
        if (controller.signal.aborted) return
        const merged = mergeDrafts(drafts)
        input = merged.input
        setDocuments(drafts)
        note = merged.conflicts.length
          ? `서류마다 값이 달라 다음 항목은 자동 입력하지 않았습니다. ${merged.conflicts.join(', ')}`
          : Object.keys(input).length ? '자동 입력 결과를 확인한 뒤 저장해 주세요.' : '자동으로 채울 정보를 찾지 못했습니다.'
        if (!drafts.some(document => document.error)) {
          setFiles([])
          fileInput.current.value = ''
        }
      } else {
        const result = await requestDraft(caseId, 'statement-draft', form.statement, controller.signal)
        if (controller.signal.aborted) return
        input = result.input
        note = result.note || '자동 입력 결과를 확인한 뒤 저장해 주세요.'
      }
      setForm(current => {
        const next = { ...current }
        for (const [key, value] of Object.entries(input)) {
          if (!current[key]?.trim()) next[key] = value
        }
        return next
      })
      setNote(note)
    } catch (cause) {
      if (!controller.signal.aborted) setError(cause.message)
    } finally {
      if (!controller.signal.aborted) setExtracting(false)
    }
  }
  return <form aria-label="사건 정보 수정" onSubmit={onSubmit} className="created-form case-info-edit-form">
        <CaseInfoFields item={item} view={view} form={form} onUpdate={update} disabled={busy || extracting} />
        <label>사고 관련 서류 (PDF·PNG·JPG·UTF-8 TXT)<input ref={fileInput} type="file" accept="application/pdf,image/png,image/jpeg,text/plain,.pdf,.png,.jpg,.jpeg,.txt" multiple disabled={busy || extracting} onChange={e => {
          setFiles(Array.from(e.target.files || [])); setDocuments([]); setError(''); setNote('')
        }} /></label>
        <div className="case-draft-action">
          <button type="button" className="pick cmbtn" onClick={extract} disabled={busy || extracting || !(files.length || form.statement.trim())}>{extracting ? '서류 읽는 중…' : 'AI로 사건 정보 채우기'}</button>
        </div>
        {files.length > 0 && <p className="wide sub">선택한 파일 {files.length}개</p>}
        {documents.length > 0 && <ul className="wide" aria-label="서류별 분석 결과" aria-live="polite">
          {documents.map((document, index) => <li key={index}>{document.filename} · {document.error || DOCUMENT_LABELS[document.document_type] || DOCUMENT_LABELS.unknown}</li>)}
        </ul>}
        {error && <p className="wide warn" role="alert">{error}</p>}
        {note && <p className="wide sub" role="status">{note}</p>}
        <div className="wide"><button className="solid-button" disabled={busy || extracting}>{busy ? '저장 중…' : '사고 내용 저장'}</button></div>
    </form>
}
