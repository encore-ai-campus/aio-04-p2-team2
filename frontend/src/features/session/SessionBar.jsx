export function SessionBar({ user, onLogout, onSettings }) {
  return <div className="session-bar">
    <span>로그인 · <strong>{user.nickname || user.name}</strong> <span className="sub">{user.email}</span></span>
    <button className="text-button" onClick={onSettings}>계정 설정</button>
    <button className="text-button" onClick={onLogout}>로그아웃</button>
  </div>
}
