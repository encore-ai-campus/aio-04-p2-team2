import { useEffect, useState } from 'react'

function ExtraFile({ file, caseId, fileBase, onChanged, readOnly }) {
  const [title, setTitle] = useState(file.title || file.name)
  const [replacement, setReplacement] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => { setTitle(file.title || file.name) }, [file.title, file.name])
  const request = async (method, body, headers = {}) => {
    setBusy(true); setError('')
    try {
      const response = await fetch(`/api/cases/${caseId}/files/${file.id}`, { method, headers, body })
      if (!response.ok) throw new Error((await response.json()).detail || '자료를 변경하지 못했습니다.')
      setReplacement(null)
      await onChanged()
    } catch (cause) { setError(cause.message) } finally { setBusy(false) }
  }
  return <div className="extra-file"><div><strong>{file.title || file.name}</strong><span className="sub">{file.name} · {(file.size / 1024).toFixed(1)}KB</span></div>
    <a href={`${fileBase}/${file.id}`}>다운로드</a>
    {!readOnly && <><label>자료 제목<input value={title} maxLength={100} onChange={event => setTitle(event.target.value)} /></label>
      <button type="button" onClick={() => request('PATCH', JSON.stringify({ title }), { 'Content-Type': 'application/json' })} disabled={busy || !title.trim() || title.trim() === (file.title || file.name)}>제목 저장</button>
      <input type="file" aria-label={`${file.title || file.name} 교체 파일`} accept=".txt,.pdf,.png,.jpg,.jpeg,.mp4,.mov" onChange={event => setReplacement(event.target.files[0] || null)} />
      <button type="button" disabled={busy || !replacement} onClick={() => request('PUT', replacement, { 'X-File-Name': encodeURIComponent(replacement.name), 'Content-Type': 'application/octet-stream' })}>파일 교체</button>
      <button type="button" disabled={busy} onClick={() => { if (window.confirm(`'${file.title || file.name}' 자료를 삭제할까요?`)) request('DELETE') }}>삭제</button></>}
    {error && <span role="alert" className="warn">{error}</span>}
  </div>
}

export default function ExtraMaterial({ files, unrecommendedFiles = [], caseId, fileBase, onChanged, readOnly }) {
  const [title, setTitle] = useState('')
  const [file, setFile] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const upload = async () => {
    if (!title.trim() || !file) return
    setBusy(true); setError('')
    try {
      const response = await fetch(`/api/cases/${caseId}/files`, { method: 'POST', headers: {
        'X-File-Name': encodeURIComponent(file.name), 'X-Evidence-Code': 'E99',
        'X-Document-Title': encodeURIComponent(title.trim()), 'Content-Type': 'application/octet-stream' }, body: file })
      if (!response.ok) throw new Error((await response.json()).detail || '추가 자료를 업로드하지 못했습니다.')
      setTitle(''); setFile(null)
      await onChanged()
    } catch (cause) { setError(cause.message) } finally { setBusy(false) }
  }
  return <section className="card"><h2>추가 자료</h2><p className="sub">추천 목록에 없는 자료도 제목을 정해 이 사건에 보관할 수 있습니다. 유형을 바꿔도 추가 자료는 유지됩니다.</p>
    {!readOnly && <div className="extra-upload"><label>자료 제목<input value={title} maxLength={100} placeholder="예: 사고 현장 약도" onChange={event => setTitle(event.target.value)} /></label><label>파일 선택<input type="file" accept=".txt,.pdf,.png,.jpg,.jpeg,.mp4,.mov" key={files.length} onChange={event => setFile(event.target.files[0] || null)} /></label><button className="solid-button" type="button" disabled={!title.trim() || !file || busy} onClick={upload}>{busy ? '업로드 중…' : '추가 자료 업로드'}</button></div>}
    {error && <p role="alert" className="warn">{error}</p>}
    {files.length ? <div className="extra-files">{files.map(item => <ExtraFile key={item.id} file={item} caseId={caseId} fileBase={fileBase} onChanged={onChanged} readOnly={readOnly} />)}</div> : <p>추가 자료가 없습니다.</p>}
    {unrecommendedFiles.length > 0 && <><h3>현재 추천 목록에서 제외된 기존 자료</h3><p className="sub">유형을 바꾸어도 파일은 삭제되지 않습니다.</p><div className="extra-files">{unrecommendedFiles.map(item => <ExtraFile key={item.id} file={item} caseId={caseId} fileBase={fileBase} onChanged={onChanged} readOnly={readOnly} />)}</div></>}
  </section>
}
