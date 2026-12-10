import { useEffect, useState } from 'react'

export function AccountPicker({ onPicked }) {
  const [accounts, setAccounts] = useState(null)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  useEffect(() => {
    fetch('/api/dev/accounts').then(r => r.json()).then(j => setAccounts(j.accounts))
      .catch(() => setError('계정 목록을 불러오지 못했습니다. 서버(FastAPI)를 먼저 켜 주세요.'))
  }, [])
  const pick = async account => {
    setBusy(account.id); setError('')
    try {
      const response = await fetch('/api/session', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ account_id: account.id }) })
      const body = await response.json()
      if (!response.ok) throw new Error(body.detail || '계정을 선택하지 못했습니다.')
      onPicked(body.user)
    } catch (cause) { setError(cause.message) } finally { setBusy('') }
  }
  return <div className="landing-shell">
    <div className="landing-top"><strong>DMA</strong><span>교통사고 자료 정리 도우미</span></div>
    <main className="landing-main">
      <span className="landing-kicker">개발용 계정</span>
      <h1>어떤 계정으로<br />진행할까요?</h1>
      <p>로그인 기능을 만들기 전까지 쓰는 개발용 계정입니다. 비밀번호 없이 고른 계정으로 사건을 만들고 봅니다.</p>
      {error && <p className="warn" role="alert">{error}</p>}
      {!accounts && !error && <p>불러오는 중…</p>}
      {accounts && <div className="account-picker">{accounts.map(account =>
        <button key={account.id} className="landing-action account-card" onClick={() => pick(account)} disabled={Boolean(busy)}>
          <span>{account.name}</span><small>{busy === account.id ? '들어가는 중…' : account.email}</small><span aria-hidden="true">→</span>
        </button>)}</div>}
      <p className="landing-note">계정마다 만든 사건이 따로 보입니다. 계정 기능 전에 만든 사건은 모든 계정에 ‘공용’으로 보입니다. 비밀번호가 없는 개발용 구분이므로 실제 개인정보는 입력하지 마세요.</p>
    </main>
  </div>
}

export function DevSessionBar({ user, onSwitch, onSettings }) {
  return <div className="dev-session-bar">
    <span>{user.provider === 'dev' ? '개발용 계정 · ' : '로그인 · '}<strong>{user.nickname || user.name}</strong> <span className="sub">{user.email}</span></span>
    {user.provider !== 'dev' && <button className="text-button" onClick={onSettings}>계정 설정</button>}
    <button className="text-button" onClick={onSwitch}>로그아웃</button>
  </div>
}
