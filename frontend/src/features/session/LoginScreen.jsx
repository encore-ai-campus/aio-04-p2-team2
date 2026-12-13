import { useEffect, useState } from 'react'
import CarLoader from '../../components/CarLoader.jsx'
import { FieldError } from '../../components/ui.jsx'
import { ChevronLeft, confirmDialog } from '../../components/ui.jsx'

const PROVIDERS = [['google', 'Google']]
// 제공자 공식 마크. 간편로그인 버튼에서만 쓴다.
const GoogleMark = () => <svg viewBox="0 0 18 18" aria-hidden="true" focusable="false">
  <path fill="#4285F4" d="M17.64 9.2c0-.64-.06-1.25-.16-1.84H9v3.48h4.84a4.14 4.14 0 0 1-1.8 2.72v2.26h2.92c1.7-1.57 2.68-3.88 2.68-6.62z" />
  <path fill="#34A853" d="M9 18c2.43 0 4.47-.8 5.96-2.18l-2.92-2.26c-.8.54-1.84.86-3.04.86-2.34 0-4.32-1.58-5.03-3.7H.96v2.33A9 9 0 0 0 9 18z" />
  <path fill="#FBBC05" d="M3.97 10.72A5.4 5.4 0 0 1 3.68 9c0-.6.1-1.18.29-1.72V4.95H.96A9 9 0 0 0 0 9c0 1.45.35 2.83.96 4.05z" />
  <path fill="#EA4335" d="M9 3.58c1.32 0 2.5.45 3.44 1.35l2.58-2.58A9 9 0 0 0 .96 4.95l3.01 2.33C4.68 5.16 6.66 3.58 9 3.58z" /></svg>
const MARKS = { google: GoogleMark }
const ProviderMark = ({ id }) => { const Mark = MARKS[id]; return <span className="provider-mark" aria-hidden="true">{Mark ? <Mark /> : null}</span> }
const Arrow = () => <span className="provider-arrow" aria-hidden="true"><svg viewBox="0 0 20 20" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"><path d="M4 10h12M11 5l5 5-5 5" /></svg></span>

// 로그인 화면 왼쪽의 예시 사건 파일. 확인한 자료는 네이비 실선 점, 확인이 남은 자료는 앰버 점선 점(앱 전체와 같은 규칙).
const SAMPLE_FILE = [
  [true, '사고 내용 기록', '저장됨'],
  [true, '블랙박스 영상 원본(앞)', '업로드됨'],
  [false, '견적서', '합계 확인 필요'],
  [false, '사고유형', '추천에서 선택 전'],
]
function CaseFilePreview() {
  return <figure className="case-file" aria-label="예시 사건 화면">
    <div className="case-file-head"><strong>교차로 접촉 사고</strong><span>예시 · 사고일 2026.11.28</span></div>
    <ul>{SAMPLE_FILE.map(([ok, name, state]) => <li key={name}><span className={`pt${ok ? ' ok' : ''}`} aria-hidden="true" /><span>{name}</span><em className={ok ? '' : 'todo'}>{state}</em></li>)}</ul>
  </figure>
}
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

export async function completeSocialLogin() {
  const query = new URLSearchParams(window.location.search)
  const fragment = new URLSearchParams(window.location.hash.slice(1))
  const body = { state: query.get('auth_state'), provider: query.get('provider'),
    access_token: fragment.get('access_token'), refresh_token: fragment.get('refresh_token'),
    expires_in: Number(fragment.get('expires_in') || 3600) }
  window.history.replaceState(null, '', window.location.pathname)
  if (!body.access_token || !body.refresh_token) {
    throw new Error(fragment.get('error') === 'access_denied' ? '간편로그인이 취소됐습니다.' : '간편로그인을 완료하지 못했습니다. 제공자 계정과 Supabase 설정을 확인해 주세요.')
  }
  const { user } = await post('/api/auth/social/session', body)
  return user
}

export function LoginScreen({ config, initialError = '' }) {
  const [email, setEmail] = useState('')
  const [step, setStep] = useState('email')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(initialError)
  const [emailError, setEmailError] = useState('')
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
    const query = new URLSearchParams(window.location.search)
    if (query.get('auth_error') === 'email_link') {
      setError('링크가 만료됐습니다. 새 링크를 요청해 주세요.')
      window.history.replaceState(null, '', window.location.pathname)
      return
    }
    if (query.get('auth_error') === 'social_start') {
      setError('간편로그인을 시작하지 못했습니다. 잠시 후 다시 시도해 주세요.')
      window.history.replaceState(null, '', window.location.pathname)
      return
    }
    if (query.get('auth_notice') === 'link_failed' && query.get('reason') === 'login_required') {
      setError('로그인이 만료됐습니다. 이메일로 다시 로그인한 뒤 연결해 주세요.')
      window.history.replaceState(null, '', window.location.pathname)
      return
    }
  }, [])
  const send = async event => {
    event?.preventDefault()
    if (busy || remaining) return
    const typed = email.trim()
    const problem = !typed ? '이메일을 적어 주세요.' : !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(typed) ? '이메일 형식을 확인해 주세요. 예: name@example.com' : ''
    if (problem) { setEmailError(problem); document.getElementById('login-email')?.focus(); return }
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
  return <div className="login-shell">
    <main className="login-main"><div className="login-intro">
      <h1>사고 기록과 필요한 자료를<br />사건 하나로 모읍니다</h1><p>사고 내용과 원본을 올리면 확인할 자료를 알려 드립니다.</p>
      <CaseFilePreview /></div>
      <section className="login-card" aria-labelledby="login-title">
        <h2 id="login-title">{step === 'email' ? '이메일로 시작하기' : '메일을 확인해 주세요'}</h2>
        <p>{step === 'email' ? '이메일로 가입하거나 로그인합니다.' : `${email}로 보낸 메일의 [확인하고 로그인]을 눌러 주세요.`}</p>
        {error && <p className="warn" role="alert">{error}</p>}
        {step === 'email' ? <form className="signup-form" onSubmit={send} noValidate><label htmlFor="login-email">이메일</label>
          <input id="login-email" type="email" required value={email} onChange={event => { setEmail(event.target.value); setEmailError('') }} autoComplete="email"
            aria-invalid={emailError ? true : undefined} aria-describedby={emailError ? 'login-email-error' : undefined} />
          <FieldError id="login-email-error">{emailError}</FieldError>
          <button className="solid-button" disabled={busy || remaining > 0 || !config?.email_ready}>{busy ? '보내는 중…' : remaining ? `${remaining}초 후 다시 요청` : '로그인 링크 받기'}</button></form>
          : <div className="signup-form"><button className="cmbtn" onClick={() => send()} disabled={busy || remaining > 0}>{busy ? '보내는 중…' : remaining ? `${remaining}초 후 다시 요청` : '메일 다시 보내기'}</button>
            <button className="btn-quiet" onClick={() => setStep('email')}>이메일 다시 입력</button></div>}
        {config && !config.email_ready && <p className="login-hint">Supabase Auth 설정이 필요합니다.</p>}
        <div className="login-divider"><span>또는 연결한 계정으로 로그인</span></div>
        <div className="login-providers">{PROVIDERS.map(([id, label]) => {
          const enabled = Boolean(config?.providers?.[id])
          return enabled ? <a key={id} className={`login-provider ${id}`}
            href={`/api/auth/social/${id}/start`}>
            <ProviderMark id={id} /><span>{label}로 로그인</span><Arrow /></a>
            : <div key={id} className={`login-provider ${id} disabled`} aria-label={`${label} ${providerStatus(config?.provider_reasons?.[id])}`}>
              <ProviderMark id={id} /><span>{label} · {providerStatus(config?.provider_reasons?.[id])}</span></div>
        })}</div>
        <p className="login-footnote">처음이라면 이메일로 가입한 뒤 연결할 수 있습니다.</p>
      </section></main></div>
}

export function NicknameSetup({ user, onDone, onLogout }) {
  const [nickname, setNickname] = useState('')
  const [checked, setChecked] = useState('')
  const [nickError, setNickError] = useState('')
  const [consentError, setConsentError] = useState(false)
  const [available, setAvailable] = useState(false)
  const [acknowledged, setAcknowledged] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const check = async () => {
    if (!nickname.trim()) { setNickError('닉네임을 적어 주세요.'); document.getElementById('nickname')?.focus(); return }
    setBusy(true); setError(''); setNickError(''); setChecked(''); setAvailable(false)
    try { const response = await fetch(`/api/auth/nickname/check?nickname=${encodeURIComponent(nickname)}`)
      const data = await response.json(); if (!response.ok) throw new Error(data.detail || '중복 확인에 실패했습니다.')
      setChecked(nickname); setAvailable(data.available)
    } catch (cause) { setError(cause.message) } finally { setBusy(false) }
  }
  const confirm = async event => {
    event.preventDefault(); if (busy) return
    if (!nickname.trim()) { setNickError('닉네임을 적어 주세요.'); document.getElementById('nickname')?.focus(); return }
    if (checked !== nickname) { setNickError('[중복 확인]을 먼저 눌러 주세요.'); return }
    if (!available) { setNickError('다른 닉네임을 적고 다시 확인해 주세요.'); document.getElementById('nickname')?.focus(); return }
    if (!acknowledged) { setConsentError(true); return }
    setBusy(true); setError('')
    try { const data = await post('/api/auth/nickname', { nickname }); onDone(data.user) }
    catch (cause) { setChecked(''); setAvailable(false); setError(cause.message) } finally { setBusy(false) }
  }
  return <div className="login-shell">
    <main className="login-main nickname-main"><section className="login-card" aria-labelledby="nickname-title">
      <h1 id="nickname-title">닉네임을 정해 주세요</h1>
      <p>Supabase Auth에서 이메일 인증을 마쳤습니다.</p><div className="nickname-email"><span>이메일</span><strong>{user.email}</strong></div>
      <form onSubmit={confirm} noValidate><label htmlFor="nickname">닉네임</label><div className="nickname-input-row">
        <input id="nickname" value={nickname} maxLength={20} autoComplete="off" onChange={event => { setNickname(event.target.value); setChecked(''); setAvailable(false); setNickError('') }} placeholder="2~20자 · 글자 사이 공백 가능" required
          aria-invalid={nickError || (checked === nickname && checked && !available) ? true : undefined} aria-describedby={nickError ? 'nickname-error' : undefined} />
        <button type="button" className="cmbtn" onClick={check} disabled={busy}>중복 확인</button></div>
        <FieldError id="nickname-error">{nickError}</FieldError>
        {checked && checked === nickname && <p className={available ? 'nickname-ok' : 'warn'} role="status">{available ? '사용할 수 있는 닉네임입니다.' : '이미 사용 중인 닉네임입니다.'}</p>}
        {error && <p className="warn" role="alert">{error}</p>}
        <label className="nickname-consent"><input type="checkbox" checked={acknowledged} onChange={event => { setAcknowledged(event.target.checked); setConsentError(false) }}
          aria-invalid={consentError || undefined} aria-describedby={consentError ? 'consent-error' : undefined} /><span>닉네임은 나중에 바꿀 수 없습니다.</span></label>
        <FieldError id="consent-error">{consentError && '위 내용을 확인했다면 체크해 주세요.'}</FieldError>
        <button className="solid-button" type="submit" disabled={busy}>{busy ? '저장 중…' : '닉네임 확정하고 시작'}</button>
      </form><button className="btn-quiet nickname-exit" onClick={onLogout}>다른 계정으로 로그인</button>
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
      setAuthError('연결 해제에 실패했습니다. 다시 요청한 뒤 가장 최근 메일의 버튼을 눌러 주세요.')
      window.history.replaceState(null, '', window.location.pathname)
    }
    if (query.get('auth_notice')) {
      if (identityInUse) {
        setAuthError('이 Google 계정은 이미 다른 계정에 연결되어 있습니다.')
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
    const label = PROVIDERS.find(([id]) => id === provider)?.[1] || provider
    if (!await confirmDialog({ title: `${label} 연결을 해제할까요?`,
      body: `${user.email}로 확인 메일을 보냅니다. 메일의 [요청 확인하기]를 클릭하셔야 해제가 됩니다.`,
      action: '해제 메일 보내기', danger: true })) return
    setBusy(true); setError('')
    try { await post('/api/auth/unlink/start', { provider }); setNotice(`${user.email}로 메일을 보냈습니다. 메일의 [요청 확인하기]를 누르면 해제됩니다.`) }
    catch (cause) { setError(cause.message) } finally { setBusy(false) }
  }
  return <div className="login-shell">
    <main className="login-main account-main"><div className="login-intro">
      <button type="button" className="btn-quiet btn-sm back-btn" onClick={onBack}><ChevronLeft size={16} />첫 화면</button>
      <h1 style={{ marginTop: 16 }}>간편인증 관리</h1><p>선택하면 해당 서비스 인증 화면으로 이동합니다.</p></div>
      <section className="login-card" aria-labelledby="account-title">
        <h2 id="account-title">계정 연결</h2><p>인증된 기본 이메일</p>
        <div className="nickname-email"><strong>{user.email}</strong></div>
        {authError && <p className="warn" role="alert">{authError}</p>}{error && <p className="warn" role="alert">{error}</p>}{notice && <p className="account-notice" role="status">{notice}</p>}
        <div className="login-providers account-providers">{data ? PROVIDERS.map(([id, label]) => {
          const linked = data.linked.includes(id)
          const enabled = Boolean(data.providers[id])
          if (!enabled) return <div key={id} className={`login-provider ${id} disabled`}><ProviderMark id={id} /><span>{label} · {providerStatus(data.provider_reasons?.[id])}</span></div>
          return <div className="account-provider" key={id}>
            {linked ? <div className={`login-provider ${id} connected`}><ProviderMark id={id} /><span>{label} 연결됨</span><span className="account-connected-mark" aria-hidden="true"><svg viewBox="0 0 20 20" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"><path d="M4.5 10.5 8 14l7.5-8" /></svg></span></div>
              : <a className={`login-provider ${id}`} href={`/api/auth/link/${id}/start`}
                  onClick={() => { setStarting(id); setError(''); setNotice('') }}>
                  <ProviderMark id={id} /><span>{starting === id ? `${label} 인증 화면으로 이동 중…` : `${label} 연결하기`}</span><Arrow /></a>}
            {linked && <button className="btn-danger btn-sm account-unlink" disabled={busy} onClick={() => startUnlink(id)}>연결 해제</button>}
          </div>
        }) : error ? <button className="cmbtn" onClick={reload}>다시 시도</button> : <CarLoader label="연결 정보를 불러오는 중" />}</div>
        <p className="login-footnote">해제해도 이메일로 로그인할 수 있습니다.</p>
      </section></main></div>
}
