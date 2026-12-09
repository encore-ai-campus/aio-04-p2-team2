import { useState } from 'react'

export default function ShareTab({ caseId, onMessage, onError, shareLink = '', setShareLink = () => {}, readOnly = false }) {
  const [busy, setBusy] = useState(false)
  const create = async () => {
    setBusy(true); onError('')
    try {
      const response = await fetch(`/api/cases/${caseId}/share-links`, { method: 'POST' })
      const result = await response.json()
      if (!response.ok) throw new Error(result.detail || '공유 링크를 만들지 못했습니다.')
      setShareLink(`${window.location.origin}${window.location.pathname}#/share/${result.token}`)
    } catch (cause) { onError(cause.message) } finally { setBusy(false) }
  }
  const revoke = async () => {
    const token = shareLink.split('/').pop()
    const response = await fetch(`/api/cases/${caseId}/share-links/${token}`, { method: 'DELETE' })
    if (response.ok) { setShareLink(''); onMessage('공유 링크를 취소했습니다.') }
    else onError('공유 링크를 취소하지 못했습니다.')
  }
  if (readOnly) return <section className="card"><h2>공유 열람 안내</h2><p>이 사건은 읽기 전용으로 공유되었습니다. 각 탭의 저장된 내용을 확인하고 사건 정보에서 원본 파일을 다운로드할 수 있습니다.</p></section>
  return <section className="card"><h2>읽기 전용 공유 링크</h2><p className="sub">링크를 받은 사람은 사건의 5개 탭과 원본 파일을 열람·다운로드할 수 있습니다. 공유 화면에는 수정·업로드·삭제·글쓰기 기능이 없습니다.</p>
    <button className="solid-button" onClick={create} disabled={busy}>{busy ? '생성 중…' : '새 공유 링크 만들기'}</button>
    {shareLink && <div className="share-link-box"><label>공유 링크<input readOnly value={shareLink} onFocus={e => e.target.select()} /></label><button className="pick cmbtn" onClick={() => navigator.clipboard.writeText(shareLink).then(() => onMessage('공유 링크를 복사했습니다.')).catch(() => onError('링크를 선택해 직접 복사해 주세요.'))}>복사</button><button className="pick cmbtn" onClick={revoke}>링크 취소</button></div>}
    <p className="sub">개발 단계에는 로그인과 접근 제어가 없습니다. 링크를 아는 사람은 열람할 수 있습니다.</p></section>
}
