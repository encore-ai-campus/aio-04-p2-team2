import { COMMUNITY_TAB } from '../../../components/Bang.jsx'

// 사건 탐색과 공유자 소통공간 진입을 제공하는 공통 헤더.
const HomeIcon = () => <svg viewBox="0 0 20 20" width="15" height="15" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
  <path d="M3.5 9 10 3.5 16.5 9M5.5 7.5V16h3.5v-4.5h2V16h3.5V7.5" /></svg>
const BoardIcon = () => <svg viewBox="0 0 20 20" width="17" height="17" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
  <path d="M4 4.5h12a1 1 0 0 1 1 1v7.5a1 1 0 0 1-1 1H9l-3.5 2.5V14H4a1 1 0 0 1-1-1V5.5a1 1 0 0 1 1-1zM6.5 8h7M6.5 10.8h4.5" /></svg>

export default function CaseHeader({ title, meta, onHome, onList, bangOpen, onBang, badge, shareAction }) {
  return <header className="workspace-header">
    <div className="workspace-title">
      {(onHome || onList) && <nav className="case-breadcrumb" aria-label="현재 위치">
        {onHome && <><button type="button" onClick={onHome}><HomeIcon />첫 화면</button><span aria-hidden="true">›</span></>}
        {onList && <><button type="button" onClick={onList}>사건 목록</button><span aria-hidden="true">›</span></>}
        <span aria-current="page">{title}</span>
      </nav>}
      <h1>{title}</h1><span className="sub">{meta}</span>
    </div>
    <div className="workspace-actions">
      {badge}
      {shareAction}
      <button type="button" className={`workspace-action${bangOpen ? ' active' : ''}`} aria-pressed={bangOpen} onClick={onBang}
        title={bangOpen ? '사건 화면으로 돌아갑니다' : '이 사건의 게시글을 봅니다'}><BoardIcon />{COMMUNITY_TAB}</button>
    </div>
  </header>
}
