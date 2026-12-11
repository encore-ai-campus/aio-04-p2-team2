// 모든 화면 맨 위에 늘 같은 높이로 붙는 상단 바. 왼쪽은 DMA 제목, 오른쪽은 로그인한 뒤에만 계정 정보와
// [간편인증 관리]·[로그아웃]. 로그인 전·대기·로그인 후 모두 높이가 같아 화면이 위아래로 밀리지 않는다.
const KeyIcon = () => <svg viewBox="0 0 20 20" width="16" height="16" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
  <circle cx="7" cy="12.5" r="3.5" /><path d="M9.6 10 16 3.6M13.5 6.1l2 2M11.6 8l1.6 1.6" /></svg>
const LogoutIcon = () => <svg viewBox="0 0 20 20" width="16" height="16" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
  <path d="M8 4H5a1.5 1.5 0 0 0-1.5 1.5v9A1.5 1.5 0 0 0 5 16h3M12.5 13.5 16 10l-3.5-3.5M16 10H8" /></svg>

export function SessionBar({ user, active, onLogout, onSettings }) {
  const name = user && (user.nickname || user.name)
  return <header className="session-bar">
    <div className="session-bar-inner">
      <div className="topbar-brand"><strong>DMA</strong><span>교통사고 자료 정리 도우미</span></div>
      {user && <div className="topbar-account">
        <div className="session-user" title={user.email}>
          <span className="session-avatar" aria-hidden="true">{[...name][0]}</span>
          <span className="session-id"><strong>{name}</strong><span>{user.email}</span></span>
        </div>
        <nav className="session-actions" aria-label="계정">
          <button className={`session-action${active ? ' active' : ''}`} onClick={onSettings} aria-current={active ? 'page' : undefined}><KeyIcon />간편인증 관리</button>
          <button className="session-action quiet" onClick={onLogout}><LogoutIcon />로그아웃</button>
        </nav>
      </div>}
    </div>
  </header>
}
