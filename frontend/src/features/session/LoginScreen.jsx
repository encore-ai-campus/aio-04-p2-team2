import { useEffect, useState } from 'react'
import { AccountPicker } from './DevSession.jsx'

const PROVIDERS = [['google', 'Google'], ['kakao', '카카오'], ['naver', '네이버']]
const providerStatus = reason => reason === 'supabase_disabled' ? 'Supabase에서 활성화 필요'
  : reason === 'status_unavailable' ? '인증 설정 확인 불가' : '준비 중'

async function post(path, body) {
  const response = await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
  const data = await response.json()
  if (!response.ok) {
    const error = new Error(data.detail || '요청을 완료하지 못했습니다.')
    error.retryAfter = Number(response.headers.get('Retry-After') || 0)
    throw error
  }
  return data
}

export function LoginScreen({ onDevPicked, onLoggedIn }) {
  const [config, setConfig] = useState(null)
  const [showDev, setShowDev] = useState(false)
  const [email, setEmail] = useState('')
  const [step, setStep] = useState('email')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [cooldownUntil, setCooldownUntil] = useState(0)
  const [remaining, setRemaining] = useState(0)
  useEffect(() => {
    if (!cooldownUntil) return
    const update = () => setRemaining(Math.max(0, Math.ceil((cooldownUntil - Date.now()) / 1000)))
    update()
    const timer = window.setInterval(update, 250)
    return () => window.clearInterval(timer)
  }, [cooldownUntil])
  useEffect(() => {
    fetch('/api/auth/providers').then(r => r.json()).then(setConfig).catch(() => setError('서버에 연결하지 못했습니다.'))
    const query = new URLSearchParams(window.location.search)
    const fragment = new URLSearchParams(window.location.hash.slice(1))
    if (query.get('auth_error') === 'email_link') {
      setError('이메일 확인 링크가 만료됐거나 유효하지 않습니다. 새 링크를 요청해 주세요.')
      window.history.replaceState(null, '', window.location.pathname)
      return
    }
    if (query.get('auth_error') === 'social_start') {
      setError('간편로그인을 시작하지 못했습니다. 잠시 후 다시 시도하거나 계정 설정을 확인해 주세요.')
      window.history.replaceState(null, '', window.location.pathname)
      return
    }
    if (query.get('auth_notice') === 'link_failed' && query.get('reason') === 'login_required') {
      setError('로그인이 만료됐습니다. 이메일로 다시 로그인한 뒤 연결해 주세요.')
      window.history.replaceState(null, '', window.location.pathname)
      return
    }
    if (!query.get('auth_state')) return
    const body = { state: query.get('auth_state'), provider: query.get('provider'),
      access_token: fragment.get('access_token'), refresh_token: fragment.get('refresh_token'),
      expires_in: Number(fragment.get('expires_in') || 3600) }
    window.history.replaceState(null, '', window.location.pathname)
    if (!body.access_token || !body.refresh_token) {
      setError(fragment.get('error') === 'access_denied' ? '간편로그인이 취소됐습니다.' : '간편로그인을 완료하지 못했습니다. 제공자 계정과 Supabase 설정을 확인해 주세요.')
      return
    }
    post('/api/auth/social/session', body).then(data => onLoggedIn(data.user)).catch(cause => setError(cause.message))
  }, [onLoggedIn])
  const send = async event => {
    event?.preventDefault()
    if (busy || remaining) return
    setBusy(true); setError('')
    try {
      const result = await post('/api/auth/email/start', { email })
      setCooldownUntil(Date.now() + result.retry_after * 1000)
      setRemaining(result.retry_after)
      setStep('sent')
    } catch (cause) {
      if (cause.retryAfter) {
        setCooldownUntil(Date.now() + cause.retryAfter * 1000)
        setRemaining(cause.retryAfter)
      }
      setError(cause.message)
    } finally { setBusy(false) }
  }
  if (showDev) return <AccountPicker onPicked={onDevPicked} />
  return <div className="login-shell"><div className="landing-top"><strong>DMA</strong><span>교통사고 자료 정리 도우미</span></div>
    <main className="login-main"><div className="login-intro"><span className="landing-kicker">사고 이후, 필요한 정보를 한곳에</span>
      <h1>사건을 차근차근<br />정리해 보세요.</h1><p>사고 내용을 기록하고, 사고유형에 맞는 자료를 확인하세요.</p></div>
      <section className="login-card" aria-labelledby="login-title"><span className="landing-kicker">이메일 인증</span>
        <h2 id="login-title">{step === 'email' ? '이메일로 시작하기' : '메일을 확인해 주세요'}</h2>
        <p>{step === 'email' ? '대표 이메일로 가입하거나 로그인합니다. 간편로그인은 가입 후 연결할 수 있습니다.' : `${email}로 보낸 메일에서 [확인하고 로그인] 버튼을 누르면 자동으로 로그인됩니다.`}</p>
        {error && <p className="warn" role="alert">{error}</p>}
        {step === 'email' ? <form className="signup-form" onSubmit={send}><label htmlFor="login-email">이메일</label>
          <input id="login-email" type="email" required value={email} onChange={event => setEmail(event.target.value)} autoComplete="email" />
          <button className="solid-button" disabled={busy || remaining > 0 || !config?.email_ready}>{busy ? '보내는 중…' : remaining ? `${remaining}초 후 다시 요청` : '로그인 링크 받기'}</button></form>
          : <div className="signup-form"><button className="text-button" onClick={() => setStep('email')}>이메일 다시 입력</button>
            <button className="text-button" onClick={() => send()} disabled={busy || remaining > 0}>{busy ? '보내는 중…' : remaining ? `${remaining}초 후 다시 요청` : '메일 다시 보내기'}</button></div>}
        {config && !config.email_ready && <p className="login-hint">Supabase Auth 설정이 필요합니다.</p>}
        <div className="login-divider"><span>또는 연결한 계정으로 로그인</span></div>
        <div className="login-providers">{PROVIDERS.map(([id, label]) => {
          const enabled = Boolean(config?.providers?.[id])
          return enabled ? <a key={id} className={`login-provider ${id}`}
            href={`/api/auth/social/${id}/start`}>
            <span className="provider-mark" aria-hidden="true">{label[0]}</span><span>{label}로 로그인</span><span aria-hidden="true">→</span></a>
            : <div key={id} className={`login-provider ${id} disabled`} aria-label={`${label} ${providerStatus(config?.provider_reasons?.[id])}`}>
              <span className="provider-mark" aria-hidden="true">{label[0]}</span><span>{label} · {providerStatus(config?.provider_reasons?.[id])}</span></div>
        })}</div>
        <p className="login-footnote">처음 이용한다면 이메일로 가입한 뒤 계정 설정에서 간편로그인을 연결해 주세요.</p>
        {config?.dev_mode && <button className="text-button" onClick={() => setShowDev(true)}>개발용 계정으로 계속</button>}
      </section></main></div>
}

export function NicknameSetup({ user, onDone, onLogout }) {
  const [nickname, setNickname] = useState('')
  const [checked, setChecked] = useState('')
  const [available, setAvailable] = useState(false)
  const [acknowledged, setAcknowledged] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const check = async () => {
    setBusy(true); setError(''); setChecked(''); setAvailable(false)
    try { const response = await fetch(`/api/auth/nickname/check?nickname=${encodeURIComponent(nickname)}`)
      const data = await response.json(); if (!response.ok) throw new Error(data.detail || '중복 확인에 실패했습니다.')
      setChecked(nickname); setAvailable(data.available)
    } catch (cause) { setError(cause.message) } finally { setBusy(false) }
  }
  const confirm = async event => {
    event.preventDefault(); if (checked !== nickname || !available || !acknowledged) return
    setBusy(true); setError('')
    try { const data = await post('/api/auth/nickname', { nickname }); onDone(data.user) }
    catch (cause) { setChecked(''); setAvailable(false); setError(cause.message) } finally { setBusy(false) }
  }
  return <div className="login-shell"><div className="landing-top"><strong>DMA</strong><span>교통사고 자료 정리 도우미</span></div>
    <main className="login-main nickname-main"><section className="login-card" aria-labelledby="nickname-title">
      <span className="landing-kicker">첫 로그인 · 마지막 단계</span><h1 id="nickname-title">닉네임을 정해 주세요</h1>
      <p>Supabase Auth에서 이메일 인증을 마쳤습니다.</p><div className="nickname-email"><span>이메일</span><strong>{user.email}</strong></div>
      <form onSubmit={confirm}><label htmlFor="nickname">닉네임</label><div className="nickname-input-row">
        <input id="nickname" value={nickname} maxLength={20} autoComplete="off" onChange={event => { setNickname(event.target.value); setChecked(''); setAvailable(false) }} placeholder="2~20자 · 글자 사이 공백 가능" required />
        <button type="button" className="analysis-tab" onClick={check} disabled={busy || !nickname.trim()}>중복 확인</button></div>
        {checked === nickname && <p className={available ? 'nickname-ok' : 'warn'} role="status">{available ? '사용할 수 있는 닉네임입니다.' : '이미 사용 중인 닉네임입니다.'}</p>}
        {error && <p className="warn" role="alert">{error}</p>}
        <label className="nickname-consent"><input type="checkbox" checked={acknowledged} onChange={event => setAcknowledged(event.target.checked)} /><span>확정한 닉네임은 나중에 변경할 수 없음을 확인했습니다.</span></label>
        <button className="solid-button" type="submit" disabled={busy || checked !== nickname || !available || !acknowledged}>{busy ? '저장 중…' : '닉네임 확정하고 시작'}</button>
      </form><button className="text-button nickname-exit" onClick={onLogout}>다른 계정으로 로그인</button>
    </section></main></div>
}

export function IdentitySettings({ user, onBack }) {
  const [data, setData] = useState(null)
  const [busy, setBusy] = useState(false)
  const [starting, setStarting] = useState('')
  const [error, setError] = useState('')
  const [authError, setAuthError] = useState('')
  const [notice, setNotice] = useState('')
  const reload = async () => {
    try {
      const response = await fetch('/api/auth/identity')
      if (!response.ok) throw new Error('연결 정보를 불러오지 못했습니다. 다시 로그인해 주세요.')
      setData(await response.json())
      setError('')
      return true
    } catch (cause) { setError(cause.message); return false }
  }
  useEffect(() => {
    const refresh = () => { if (document.visibilityState === 'visible') reload() }
    const onStorage = event => {
      if (event.key === 'dma-auth-links-updated') {
        reload().then(ok => { if (ok) setNotice('간편로그인 연결을 해제했습니다.') })
      }
    }
    window.addEventListener('focus', refresh)
    document.addEventListener('visibilitychange', refresh)
    window.addEventListener('storage', onStorage)
    reload(); const query = new URLSearchParams(window.location.search)
    const fragment = new URLSearchParams(window.location.hash.slice(1))
    const identityInUse = query.get('reason') === 'identity_in_use' || fragment.get('error_code') === 'identity_already_exists'
      || (fragment.get('error_description') || '').toLowerCase().includes('already linked to another user')
    if (query.get('auth_error') === 'email_link') {
      setAuthError('이메일 확인에 실패해 간편로그인 연결이 해제되지 않았습니다. 연결 해제를 다시 요청하고 가장 최근에 받은 메일의 버튼을 눌러 주세요.')
      window.history.replaceState(null, '', window.location.pathname)
    }
    if (query.get('auth_notice')) {
      if (identityInUse) {
        setAuthError('이 간편인증 계정은 이미 다른 DMA 계정에 연결되어 있어 등록할 수 없습니다. 연결된 DMA 계정에서 해제한 뒤 다시 시도해 주세요.')
      } else {
        setNotice(query.get('auth_notice') === 'linked' ? '간편로그인이 연결됐습니다.' : query.get('auth_notice') === 'unlinked' ? '간편로그인 연결을 해제했습니다.'
          : query.get('reason') === 'manual_linking' ? 'Supabase Auth에서 Allow manual linking 설정을 확인해 주세요.'
          : '연결을 완료하지 못했습니다. 제공자 설정을 확인하고 다시 시도해 주세요.')
      }
      window.history.replaceState(null, '', window.location.pathname)
    }
    return () => {
      window.removeEventListener('focus', refresh)
      document.removeEventListener('visibilitychange', refresh)
      window.removeEventListener('storage', onStorage)
    }
  }, [])
  const startUnlink = async provider => {
    setBusy(true); setError('')
    try { await post('/api/auth/unlink/start', { provider }); setNotice(`${user.email}로 확인 메일을 보냈습니다. 아직 간편로그인이 연결된 상태입니다. DMA에 로그인한 브라우저에서 메일의 [요청 확인하기] 버튼을 누르면 해제됩니다.`) }
    catch (cause) { setError(cause.message) } finally { setBusy(false) }
  }
  return <div className="login-shell"><div className="landing-top"><strong>DMA</strong><span>교통사고 자료 정리 도우미</span></div>
    <main className="login-main account-main"><div className="login-intro"><span className="landing-kicker">계정 설정</span>
      <h1>자주 쓰는 계정으로<br />편하게 로그인하세요.</h1><p>연결할 서비스를 선택하면 해당 서비스의 인증 화면으로 이동합니다.</p>
      <button className="text-button" onClick={onBack}>← 첫 화면으로</button></div>
      <section className="login-card" aria-labelledby="account-title"><span className="landing-kicker">간편로그인 관리</span>
        <h2 id="account-title">계정 연결</h2><p>인증된 기본 이메일</p>
        <div className="nickname-email"><strong>{user.email}</strong></div>
        {authError && <p className="warn" role="alert">{authError}</p>}{error && <p className="warn" role="alert">{error}</p>}{notice && <p className="account-notice" role="status">{notice}</p>}
        <div className="login-providers account-providers">{data ? PROVIDERS.map(([id, label]) => {
          const linked = data.linked.includes(id)
          const enabled = Boolean(data.providers[id])
          if (!enabled) return <div key={id} className={`login-provider ${id} disabled`}><span className="provider-mark" aria-hidden="true">{label[0]}</span><span>{label} · {providerStatus(data.provider_reasons?.[id])}</span></div>
          return <div className="account-provider" key={id}>
            {linked ? <div className={`login-provider ${id} connected`}><span className="provider-mark" aria-hidden="true">{label[0]}</span><span>{label} 연결됨</span><span className="account-connected-mark" aria-hidden="true">✓</span></div>
              : <a className={`login-provider ${id}`} href={`/api/auth/link/${id}/start`}
                  onClick={() => { setStarting(id); setError(''); setNotice('') }}>
                  <span className="provider-mark" aria-hidden="true">{label[0]}</span><span>{starting === id ? `${label} 인증 화면으로 이동 중…` : `${label} 연결하기`}</span><span aria-hidden="true">→</span></a>}
            {linked && <button className="text-button account-unlink" disabled={busy} onClick={() => startUnlink(id)}>연결 해제</button>}
          </div>
        }) : error ? <button className="text-button" onClick={reload}>연결 정보 다시 불러오기</button> : <p>연결 정보를 불러오는 중…</p>}</div>
        <p className="login-footnote">연결을 해제해도 기본 이메일로 로그인할 수 있습니다.</p>
      </section></main></div>
}
