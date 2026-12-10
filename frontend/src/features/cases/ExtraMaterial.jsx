import { useEffect, useState } from 'react'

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
export const progressLabel = progress => progress < 100 ? `올리는 중 ${progress}%` : '저장 중…'

function ExtraFile({ file, caseId, fileBase, onChanged, readOnly }) {
  const [title, setTitle] = useState(file.title || file.name)
  const [replacement, setReplacement] = useState(null)
  const [busy, setBusy] = useState(false)
  const [progress, setProgress] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => { setTitle(file.title || file.name) }, [file.title, file.name])
  const url = `/api/cases/${caseId}/files/${file.id}`
  const run = async action => {
    setBusy(true); setError('')
    try {
      await action()
      setReplacement(null)
      await refresh(onChanged)
    } catch (cause) { setError(cause.message) } finally { setBusy(false); setProgress(null) }
  }
  const pick = picked => {
    const problem = picked ? checkFile(picked) : ''
    setError(problem); setReplacement(picked && !problem ? picked : null)
  }
  return <div className="extra-file"><div><strong>{file.title || file.name}</strong><span className="sub">{file.name} · {(file.size / 1024).toFixed(1)}KB</span></div>
    <a href={`${fileBase}/${file.id}`}>다운로드</a>
    {!readOnly && <><label>자료 제목<input value={title} maxLength={100} onChange={event => setTitle(event.target.value)} /></label>
      <button type="button" onClick={() => run(() => sendChange(url, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ title }) }, '제목을 저장하지 못했습니다.'))} disabled={busy || !title.trim() || title.trim() === (file.title || file.name)}>제목 저장</button>
      <input type="file" key={file.sha256} aria-label={`${file.title || file.name} 교체 파일`} accept=".txt,.pdf,.png,.jpg,.jpeg,.mp4,.mov" onChange={event => pick(event.target.files[0] || null)} />
      <button type="button" disabled={busy || !replacement} onClick={() => run(() => { setProgress(0); return sendFile(url, 'PUT', replacement, {}, setProgress) })}>{progress === null ? '파일 교체' : progressLabel(progress)}</button>
      {progress !== null && <progress max="100" value={progress} aria-label="업로드 진행률" />}
      <button type="button" disabled={busy} onClick={() => { if (window.confirm(`'${file.title || file.name}' 자료를 삭제할까요?`)) run(() => sendChange(url, { method: 'DELETE' }, '삭제하지 못했습니다.')) }}>삭제</button></>}
    {error && <span role="alert" className="warn">{error}</span>}
  </div>
}

export default function ExtraMaterial({ files, unrecommendedFiles = [], caseId, fileBase, onChanged, readOnly }) {
  const [title, setTitle] = useState('')
  const [file, setFile] = useState(null)
  const [busy, setBusy] = useState(false)
  const [progress, setProgress] = useState(0)
  const [error, setError] = useState('')
  const pick = picked => {
    const problem = picked ? checkFile(picked) : ''
    setError(problem); setFile(picked && !problem ? picked : null)
  }
  const upload = async () => {
    if (!title.trim() || !file) return
    setBusy(true); setError(''); setProgress(0)
    try {
      await sendFile(`/api/cases/${caseId}/files`, 'POST', file, { 'X-Evidence-Code': 'E99', 'X-Document-Title': encodeURIComponent(title.trim()) }, setProgress)
      setTitle(''); setFile(null)
      await refresh(onChanged)
    } catch (cause) { setError(cause.message) } finally { setBusy(false) }
  }
  return <section className="card"><h2>추가 자료</h2><p className="sub">추천 목록에 없는 자료도 제목을 정해 이 사건에 보관할 수 있습니다. 유형을 바꿔도 추가 자료는 유지됩니다.</p>
    {!readOnly && <div className="extra-upload"><label>자료 제목<input value={title} maxLength={100} placeholder="예: 사고 현장 약도" onChange={event => setTitle(event.target.value)} /></label><label>파일 선택<input type="file" accept=".txt,.pdf,.png,.jpg,.jpeg,.mp4,.mov" key={files.length} onChange={event => pick(event.target.files[0] || null)} /></label><button className="solid-button" type="button" disabled={!title.trim() || !file || busy} onClick={upload}>{busy ? progressLabel(progress) : '추가 자료 업로드'}</button>{busy && <progress max="100" value={progress} aria-label="업로드 진행률" />}</div>}
    {error && <p role="alert" className="warn">{error}</p>}
    {files.length ? <div className="extra-files">{files.map(item => <ExtraFile key={item.id} file={item} caseId={caseId} fileBase={fileBase} onChanged={onChanged} readOnly={readOnly} />)}</div> : <p>추가 자료가 없습니다.</p>}
    {unrecommendedFiles.length > 0 && <><h3>현재 추천 목록에서 제외된 기존 자료</h3><p className="sub">유형을 바꾸어도 파일은 삭제되지 않습니다.</p><div className="extra-files">{unrecommendedFiles.map(item => <ExtraFile key={item.id} file={item} caseId={caseId} fileBase={fileBase} onChanged={onChanged} readOnly={readOnly} />)}</div></>}
  </section>
}
