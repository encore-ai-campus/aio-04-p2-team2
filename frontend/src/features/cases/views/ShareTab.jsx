import { useEffect, useState } from 'react'

const shareUrl = token => `${window.location.origin}${window.location.pathname}#/share/${token}`

export default function ShareTab({ caseId, onMessage = () => {}, onError = () => {}, readOnly = false }) {
  const [links, setLinks] = useState(null)
  const [label, setLabel] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const load = async () => {
    const response = await fetch(`/api/cases/${caseId}/share-links`)
    const body = await response.json()
    if (!response.ok) throw new Error(body.detail || '공유 링크 목록을 불러오지 못했습니다.')
    setLinks(body.links)
  }
  useEffect(() => { if (!readOnly) load().catch(cause => setError(cause.message)) }, [caseId, readOnly])
  const create = async event => {
    event.preventDefault()
    if (!label.trim()) return
    setBusy(true); setError(''); onError('')
    try {
      const response = await fetch(`/api/cases/${caseId}/share-links`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ label: label.trim() }),
      })
      const body = await response.json()
      if (!response.ok) throw new Error(body.detail || '공유 링크를 만들지 못했습니다.')
      setLabel(''); await load(); onMessage('공유 링크를 만들었습니다.')
    } catch (cause) { setError(cause.message) } finally { setBusy(false) }
  }
  const cancel = async link => {
    if (!window.confirm(`'${link.label}' 공유를 취소할까요? 취소한 링크는 다시 열 수 없습니다.`)) return
    setBusy(true); setError('')
    try {
      const response = await fetch(`/api/cases/${caseId}/share-links/${link.id}/revoke`, { method: 'PATCH' })
      if (!response.ok) throw new Error((await response.json()).detail || '공유를 취소하지 못했습니다.')
      await load(); onMessage('공유를 취소했습니다.')
    } catch (cause) { setError(cause.message) } finally { setBusy(false) }
  }
  const copy = async link => {
    try { await navigator.clipboard.writeText(shareUrl(link.token)); onMessage('공유 링크를 복사했습니다.') }
    catch { setError('링크를 선택해 직접 복사해 주세요.') }
  }
  if (readOnly) return <section className="card"><h2>공유 열람 안내</h2><p>사건 정보와 자료를 읽을 수 있습니다. 공유자 소통공간에는 이 링크와 DMA 사용자의 글, DMA 사용자가 전체 공개한 다른 공유자의 글이 표시됩니다.</p></section>
  return <section className="card"><h2>사건 공유 링크</h2>
    <p className="sub">도움을 받을 사람마다 명칭을 정해 링크를 만드세요. 같은 링크를 쓰는 사람은 한 공유자로 취급됩니다. 링크는 삭제되지 않으며 공유 취소 후에는 접근할 수 없습니다.</p>
    <form className="share-create-form" onSubmit={create}><label>공유 링크 명칭
      <input value={label} maxLength={60} placeholder="예: 담당 변호사" onChange={event => setLabel(event.target.value)} required />
    </label><button className="solid-button" disabled={busy || !label.trim()}>{busy ? '생성 중…' : '공유 링크 만들기'}</button></form>
    {error && <p role="alert" className="warn">{error}</p>}
    <div className="share-link-list">{links === null ? <p>공유 링크를 불러오는 중…</p> : links.length === 0 ? <p>만든 공유 링크가 없습니다.</p> : links.map(link =>
      <div className="share-link-row" key={link.id}><div><strong>{link.label}</strong><span className="sub">{link.revoked_at ? '공유 취소됨' : '공유 중'} · {new Date(link.created_at).toLocaleString('ko-KR')}</span></div>
        {link.token && !link.revoked_at && <><input aria-label={`${link.label} 공유 링크`} readOnly value={shareUrl(link.token)} onFocus={event => event.target.select()} />
          <button type="button" className="pick cmbtn" onClick={() => copy(link)}>복사</button></>}
        {!link.revoked_at && <button type="button" className="pick cmbtn" disabled={busy} onClick={() => cancel(link)}>공유 취소</button>}
      </div>)}</div>
    {links?.some(link => !link.token) && <p className="sub">기존 링크 중 일부는 주소를 다시 표시할 수 없습니다. 새 링크를 만들어 전달할 수 있습니다.</p>}
  </section>
}
