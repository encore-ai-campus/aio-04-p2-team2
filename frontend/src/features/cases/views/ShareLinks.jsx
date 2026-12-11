import { useId, useRef, useState } from 'react'
import { CloseIcon, FieldError } from '../../../components/ui.jsx'

const shareUrl = token => `${window.location.origin}${window.location.pathname}#/share/${token}`

export default function ShareLinks({ caseId, caseTitle, onChanged }) {
  const trigger = useRef(null)
  const dialog = useRef(null)
  const titleId = useId()
  const [links, setLinks] = useState(null)
  const [label, setLabel] = useState('')
  const [labelEmpty, setLabelEmpty] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const load = async () => {
    const response = await fetch(`/api/cases/${caseId}/share-links`)
    const body = await response.json()
    if (!response.ok) throw new Error(body.detail || '공유 링크 목록을 불러오지 못했습니다.')
    setLinks(body.links.map(link => ({ ...link, enabled: !link.revoked_at })))
  }
  const open = async () => {
    trigger.current.focus()
    dialog.current.showModal()
    if (busy) return
    setBusy(true); setError(''); setMessage('')
    try { await load() }
    catch (cause) { setError(cause.message) }
    finally { setBusy(false) }
  }
  const create = async event => {
    event.preventDefault()
    if (busy) return
    if (!label.trim()) { setLabelEmpty(true); event.currentTarget.querySelector('input')?.focus(); return }
    setBusy(true); setError(''); setMessage('')
    try {
      const response = await fetch(`/api/cases/${caseId}/share-links`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ label: label.trim() }),
      })
      const body = await response.json()
      if (!response.ok) throw new Error(body.detail || '공유 링크를 만들지 못했습니다.')
      setLabel(''); onChanged(); await load(); setMessage('공유 링크를 만들었습니다.')
    } catch (cause) { setError(cause.message) } finally { setBusy(false) }
  }
  const toggle = async (link, enabled) => {
    if (busy) return
    setBusy(true); setError(''); setMessage('')
    try {
      const response = await fetch(`/api/cases/${caseId}/share-links/${link.id}/status`, {
        method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ enabled }),
      })
      const body = await response.json()
      if (!response.ok) throw new Error(body.detail || '공유 상태를 바꾸지 못했습니다.')
      setLinks(current => current.map(row => row.id === link.id ? { ...row, enabled: body.enabled } : row))
      onChanged()
      setMessage(body.enabled ? '공유를 켰습니다.' : '공유를 껐습니다.')
    } catch (cause) { setError(cause.message) } finally { setBusy(false) }
  }
  const copy = async link => {
    setError(''); setMessage('')
    try { await navigator.clipboard.writeText(shareUrl(link.token)); setMessage('공유 링크를 복사했습니다.') }
    catch { setError('링크를 선택해 직접 복사해 주세요.') }
  }
  return <>
    <button ref={trigger} type="button" className="workspace-action" aria-haspopup="dialog" onClick={open}>사건 공유</button>
    <dialog ref={dialog} className="share-dialog" aria-labelledby={titleId}>
      <header className="share-dialog-header"><h2 id={titleId}>사건 공유</h2>
        <form method="dialog"><button className="btn-quiet btn-sm"><CloseIcon size={16} />닫기</button></form></header>
      <p className="sub share-description">링크를 받은 사람은 <strong>「{caseTitle}」</strong>의 사건 정보와 자료를 열람할 수 있습니다. 공유를 끄면 접근이 중단되고, 다시 켜면 같은 링크로 열 수 있습니다.</p>
      <form className="share-create-form" onSubmit={create} noValidate><label>공유 대상 이름
        <input value={label} maxLength={60} placeholder="예: 담당 변호사" onChange={event => { setLabel(event.target.value); setLabelEmpty(false) }} required
          aria-invalid={labelEmpty || undefined} aria-describedby={labelEmpty ? `${titleId}-label-error` : undefined} />
      </label><button className="solid-button" disabled={busy}>공유 링크 만들기</button></form>
      <FieldError id={`${titleId}-label-error`}>{labelEmpty && '누구에게 공유하는지 이름을 적어 주세요.'}</FieldError>
      <div className="share-feedback">
        <p role="alert" className="warn">{error}</p>
        <p role="status">{error ? '' : message}</p>
      </div>
      <div className="share-link-list">{links === null ? busy && <p>공유 링크를 불러오는 중…</p> : links.length === 0 ? <p>이 사건에 만든 공유 링크가 없습니다.</p> : links.map(link =>
        <div className="share-link-row" key={link.id}><div><strong>{link.label}</strong><span className="sub">{new Date(link.created_at).toLocaleString('ko-KR')}</span></div>
          <label className="toggle-switch share-link-switch"><input type="checkbox" role="switch" aria-label={`${link.label} 공유`}
            checked={link.enabled} aria-disabled={busy} onChange={event => toggle(link, event.target.checked)} />
            <span aria-hidden="true">{link.enabled ? '공유 중' : '공유 꺼짐'}</span></label>
          {link.token && <div className="share-link-reveal" aria-hidden={!link.enabled} inert={link.enabled ? undefined : ''}>
            <div className="share-link-address">
              <input aria-label={`${link.label} 공유 링크`} readOnly value={shareUrl(link.token)} onFocus={event => event.target.select()} />
              <button type="button" className="pick cmbtn" aria-label={`${link.label} 링크 복사`} onClick={() => copy(link)}>링크 복사</button>
            </div>
          </div>}
        </div>)}</div>
      {links?.some(link => !link.token) && <p className="sub">기존 링크 중 일부는 주소를 다시 표시할 수 없습니다. 새 링크를 만들어 전달할 수 있습니다.</p>}
    </dialog>
  </>
}
