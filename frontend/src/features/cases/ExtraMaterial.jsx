import { useRef, useState } from 'react'
import { FileRow as FileItem, UploadIcon, confirmDialog, fileMeta } from '../../components/ui.jsx'

// 업로드 공통 코드: 자료 추천 칸(ChartAnalysis)도 같이 쓴다.
const MB = 1024 * 1024
const ALLOWED = ['txt', 'pdf', 'png', 'jpg', 'jpeg', 'mp4', 'mov']
// 서버(materials.py)의 제한과 같은 값: 영상 100MB, 그 밖 10MB
const limitOf = ext => (ext === 'mp4' || ext === 'mov') ? 100 * MB : 10 * MB
export const checkFile = file => {
  const ext = file.name.split('.').pop().toLowerCase()
  if (!ALLOWED.includes(ext)) return `.${ext} 파일은 올릴 수 없습니다. (${ALLOWED.join(', ')})`
  if (file.size > limitOf(ext)) return `파일이 ${limitOf(ext) / MB}MB를 넘습니다. (현재 ${(file.size / MB).toFixed(1)}MB)`
  return ''
}
// fetch는 올리는 진행률을 알 수 없어 XMLHttpRequest로 보낸다.
export const sendFile = (url, method, file, headers, onProgress) => new Promise((resolve, reject) => {
  const xhr = new XMLHttpRequest()
  xhr.open(method, url)
  const all = { 'X-File-Name': encodeURIComponent(file.name), 'Content-Type': 'application/octet-stream', ...headers }
  Object.entries(all).forEach(([key, value]) => xhr.setRequestHeader(key, value))
  xhr.upload.onprogress = e => e.lengthComputable && onProgress(Math.round(e.loaded / e.total * 100))
  xhr.onerror = () => reject(new Error('네트워크 오류로 파일을 올리지 못했습니다. 다시 시도해 주세요.'))
  xhr.onload = () => {
    let result = {}
    try { result = JSON.parse(xhr.responseText) } catch { /* 본문 없음 */ }
    xhr.status >= 200 && xhr.status < 300 ? resolve(result) : reject(new Error(result.detail || '파일을 저장하지 못했습니다.'))
  }
  xhr.send(file)
})
export const sendChange = async (url, options, fallback) => {
  const response = await fetch(url, options).catch(() => { throw new Error('네트워크 오류입니다. 다시 시도해 주세요.') })
  if (!response.ok) throw new Error((await response.json().catch(() => ({}))).detail || fallback)
}
// 저장은 성공하고 화면 갱신만 실패한 경우를 실패로 오해해 다시 올리지 않게 알린다.
export const refresh = async onChanged => {
  try { await onChanged() } catch { throw new Error('저장은 됐지만 화면을 갱신하지 못했습니다. 같은 작업을 다시 하지 말고, 새로고침한 뒤 사건을 다시 열어 확인해 주세요.') }
}
// 서버(materials.py)의 DUPLICATE와 같은 문구
export const DUPLICATE = '이미 같은 내용의 견적서가 등록된 상태입니다'
export const progressLabel =progress => progress < 100 ? `올리는 중 ${progress}%` : '저장 중…'

// 추천 자료와 추가 자료가 같이 쓰는 한 줄: 왼쪽 이름, 오른쪽 파일 상자.
// 고르거나 끌어다 놓으면 바로 올린다. 여러 개는 순서대로, 안 되는 파일은 건너뛰고 이유를 모아 알린다.
// headers가 없으면 올리기 없이 목록만 보여준다. headers(file)은 파일마다 올릴 때 붙일 값을 돌려준다.
export function FileRow({ name, head, headers, blocked = '', files, caseId, fileBase, onChanged, readOnly, confirmedFileIds = [], onSaved }) {
  const [busy, setBusy] = useState(false)
  const [progress, setProgress] = useState(0)
  const [sending, setSending] = useState('')
  const [over, setOver] = useState(false)
  const [error, setError] = useState('')
  const addInput = useRef(null)
  const canUpload = !readOnly && Boolean(headers)
  const upload = async picked => {
    if (!picked.length || busy) return
    if (blocked) { setError(blocked); return }
    const failed = []
    let saved = false
    setBusy(true); setError('')
    try {
      for (const file of picked) {
        const problem = checkFile(file)
        if (problem) { failed.push(`${file.name}: ${problem}`); continue }
        setSending(file.name); setProgress(0)
        const send = extra => sendFile(`/api/cases/${caseId}/files`, 'POST', file, { ...headers(file), ...extra }, setProgress)
        try {
          try { await send() } catch (cause) {
            if (cause.message !== DUPLICATE) throw cause
            if (!await confirmDialog({ title: `'${file.name}' 파일을 한 번 더 올릴까요?`, body: `${DUPLICATE}.`, action: '중복 등록' })) continue
            await send({ 'X-Allow-Duplicate': '1' })
          }
        } catch (cause) { failed.push(`${file.name}: ${cause.message}`); continue }
        saved = true
        await refresh(onChanged)
      }
    } catch (cause) { failed.push(cause.message) }
    setBusy(false); setError(failed.join(' / '))
    if (saved) onSaved?.()
  }
  const take = input => { const picked = [...input.files]; input.value = ''; upload(picked) }  // 비워야 같은 파일을 다시 고를 수 있다
  const drop = e => { e.preventDefault(); setOver(false); upload([...e.dataTransfer.files]) }
  const remove = async file => {
    const effect = confirmedFileIds.includes(file.id) ? '확인한 견적서라 계산표·수리 견적일·견적서 합계·사고 경위 맵의 견적 값에서도 빠지거나 바뀝니다. ' : ''
    if (!await confirmDialog({ title: `'${file.name}' 파일을 삭제할까요?`, body: `${effect}되돌릴 수 없습니다.`, action: '삭제', danger: true })) return
    setBusy(true); setError('')
    try {
      await sendChange(`/api/cases/${caseId}/files/${file.id}`, { method: 'DELETE' }, '삭제하지 못했습니다.')
      await refresh(onChanged)
    } catch (cause) { setError(cause.message) } finally { setBusy(false) }
  }
  return <div className="material-row">
    <div>{head}</div>
    <div className="material-actions">
      <div className={`drop-box${over ? ' over' : ''}`} {...(canUpload ? { onDrop: drop, onDragOver: e => { e.preventDefault(); setOver(true) }, onDragLeave: e => { if (!e.currentTarget.contains(e.relatedTarget)) setOver(false) } } : {})}>
        {(files.length > 0 || (busy && sending)) && <ul className="file-list">{[...files].reverse().map(file =>
          <FileItem key={file.id} name={file.name} href={`${fileBase}/${file.id}`} meta={fileMeta(file)} busy={busy} onRemove={readOnly ? undefined : () => remove(file)} />)}
          {busy && sending && <FileItem name={sending} meta=""><span className="file-progress"><span><i style={{ width: `${Math.round(progress)}%` }} /></span><span>{progressLabel(progress)}</span></span></FileItem>}
        </ul>}
        {!canUpload ? !files.length && <span className="sub">올린 파일 없음</span> : <>
          <button type="button" className="drop-hint" aria-label={`${name} 파일 올리기`} onClick={() => blocked ? setError(blocked) : addInput.current.click()} disabled={busy}>{busy ? '올리는 중…' : <><UploadIcon size={16} />파일을 끌어다 놓거나 <b>파일 선택</b></>}</button>
          <input ref={addInput} type="file" multiple hidden accept=".txt,.pdf,.png,.jpg,.jpeg,.mp4,.mov" onChange={e => take(e.target)} />
        </>}
      </div>
      {error && <span role="alert" className="warn">{error}</span>}
    </div>
  </div>
}

// 추가 자료는 제목이 같은 파일끼리 한 줄로 묶는다. 제목을 고치면 그 줄의 파일이 모두 바뀐다.
function TitleHead({ title, ids, caseId, onChanged }) {
  const [value, setValue] = useState(title)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const next = value.trim()
  const save = async event => {
    event.preventDefault()
    if (!next || next === title || busy) return
    setBusy(true); setError('')
    try {
      for (const id of ids) await sendChange(`/api/cases/${caseId}/files/${id}`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ title: next }) }, '제목을 저장하지 못했습니다.')
      await refresh(onChanged)
    } catch (cause) { setError(cause.message) } finally { setBusy(false) }
  }
  return <form className="title-edit" onSubmit={save}>
    <input aria-label={`${title} 자료 제목`} value={value} maxLength={100} onChange={event => setValue(event.target.value)} />
    {next && next !== title && <button type="submit" className="cmbtn btn-sm" disabled={busy}>저장</button>}
    {error && <span role="alert" className="warn">{error}</span>}
  </form>
}

export default function ExtraMaterial({ files, unrecommendedFiles = [], caseId, fileBase, onChanged, readOnly }) {
  const [title, setTitle] = useState('')
  const rows = (list, canAdd) => {
    const groups = new Map()
    for (const file of [...list].reverse()) {
      const key = file.title || file.name
      groups.set(key, [file, ...(groups.get(key) || [])])  // 서버 순서(최신 먼저)를 유지한다
    }
    return [...groups].map(([name, group]) => <FileRow key={name} name={name} files={group} caseId={caseId} fileBase={fileBase} onChanged={onChanged} readOnly={readOnly}
      head={readOnly ? <strong>{name}</strong> : <TitleHead title={name} ids={group.map(file => file.id)} caseId={caseId} onChanged={onChanged} />}
      headers={canAdd ? () => ({ 'X-Evidence-Code': 'E99', 'X-Document-Title': encodeURIComponent(name) }) : undefined} />)
  }
  return <section className="card"><h2>추가 자료</h2><p className="sub">추천 목록에 없는 자료도 제목을 정해 이 사건에 보관할 수 있습니다. 유형을 바꿔도 추가 자료는 유지됩니다.</p>
    <div className="material-list">{rows(files, true)}
      {!readOnly && <FileRow name="새 추가 자료" files={[]} caseId={caseId} fileBase={fileBase} onChanged={onChanged}
        head={<div className="title-edit"><input aria-label="새 자료 제목" value={title} maxLength={100} placeholder="새 자료 제목 (예: 사고 현장 약도)" onChange={event => setTitle(event.target.value)} /></div>}
        headers={() => ({ 'X-Evidence-Code': 'E99', 'X-Document-Title': encodeURIComponent(title.trim()) })}
        blocked={title.trim() ? '' : '자료 제목을 먼저 입력해 주세요.'} onSaved={() => setTitle('')} />}
    </div>
    {readOnly && !files.length && <p>추가 자료가 없습니다.</p>}
    {unrecommendedFiles.length > 0 && <><h3>현재 추천 목록에서 제외된 기존 자료</h3><p className="sub">유형을 바꾸어도 파일은 삭제되지 않습니다.</p><div className="material-list">{rows(unrecommendedFiles, false)}</div></>}
  </section>
}
