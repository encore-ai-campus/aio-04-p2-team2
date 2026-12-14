import { useEffect, useId, useReducer } from 'react'
import { createPortal } from 'react-dom'

// 기다리는 동안 보여 주는 차 모양 로딩바. 어디에서 쓰든 항상 창의 정가운데에 하나만 뜬다.
// 작업 이름(label)을 화면과 화면 읽기 프로그램에 함께 보여 준다.
// progress(0~100)를 주면 그만큼 차가 나아가고, 없으면 차가 길을 따라 반복해서 달린다.

// 여러 곳이 동시에 기다려도 가운데에는 먼저 시작한 로딩바 하나만 그린다.
const active = []
const listeners = new Set()
const notify = () => listeners.forEach(update => update())

function useShown(id) {
  const [, rerender] = useReducer(count => count + 1, 0)
  useEffect(() => {
    active.push(id); listeners.add(rerender); notify()
    return () => { active.splice(active.indexOf(id), 1); listeners.delete(rerender); notify() }
  }, [id])
  return active[0] === id
}

function Car() {
  return <svg className="car-loader-car" viewBox="0 0 48 24" aria-hidden="true" focusable="false">
    <path className="car-wind" d="M-7 9h5M-9 13h6M-6 17h4" />
    <path className="car-body" d="M3 17v-4.4c0-1.2.8-2 2-2.1l6-.5 5.2-4.6c.7-.6 1.5-.9 2.4-.9h10.6c1 0 1.9.4 2.5 1.1L36 10l6.4 1c1.5.2 2.6 1.5 2.6 3v3c0 .6-.4 1-1 1H4c-.6 0-1-.4-1-1z" />
    <path className="car-glass" d="M17.6 9.6l3-3h4.4v3zM26.8 6.6h2.9c.5 0 .9.2 1.2.5l2.5 2.5h-6.6z" />
    <rect className="car-light" x="42.6" y="12.2" width="2.4" height="1.8" rx=".8" />
    {[13, 35].map(x => <g className="car-wheel" key={x}>
      <circle cx={x} cy="18" r="3.9" className="car-tire" />
      <circle cx={x} cy="18" r="1.6" className="car-hub" />
      <path d={`M${x - 1.6} 18h3.2`} className="car-spoke" />
    </g>)}
  </svg>
}

export default function CarLoader({ progress, label = '불러오는 중' }) {
  const shown = useShown(useId())
  if (!shown) return null
  const known = Number.isFinite(progress)
  const value = known ? Math.max(0, Math.min(100, Math.round(progress))) : undefined
  // body에 바로 붙여, 부모 칸의 위치·스크롤·transform과 상관없이 창 기준으로 가운데에 놓는다.
  return createPortal(<div className="page-loader">
    <div className={`car-loader${known ? ' known' : ''}`} role="status" aria-live="polite"
      style={known ? { '--car-progress': value / 100 } : undefined}>
      <strong className="car-loader-title">잠시만 기다려 주세요</strong>
      <span className="car-loader-label">{label}</span>
      <div className="car-loader-track" role="progressbar" aria-label={label}
        aria-valuemin={known ? 0 : undefined} aria-valuemax={known ? 100 : undefined} aria-valuenow={value}>
        <div className="car-loader-lane"><span className="car-loader-runner"><Car /></span></div>
        <div className="car-loader-road"><span className="car-loader-fill" /></div>
      </div>
      {known && <span className="car-loader-percent">{value}%</span>}
    </div>
  </div>, document.body)
}
