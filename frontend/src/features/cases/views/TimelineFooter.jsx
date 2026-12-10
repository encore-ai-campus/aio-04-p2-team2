import { Fragment } from 'react'

export default function TimelineFooter({ view, selected, onTimeline, onInput }) {
  const timeline = view.timeline, gaps = view.timeline_gaps || []
  return <footer className="band" aria-label="사건 타임라인"><div className="tb" role="group" aria-label="하단 타임라인">{timeline.length ? timeline.map(row => { const gap = gaps.find(item => item.after === row.no); return <Fragment key={row.no}>
      <button className="dot" onClick={() => onTimeline(row.no)} aria-label={`${row.no}. ${row.title} ${row.when} ${row.clock}`}><span className={'pt' + (selected === row.no ? ' ok' : '')} /><span className="lb">{row.title}</span><span className="sub">{row.when} {row.clock}</span></button>
      {gap && <span className="gap" title={gap.basis}>{gap.text}</span>}</Fragment> }) : <button className="dot" onClick={onInput}><span className="pt" /><span className="lb">시간 정보 없음 · 사건 정보 보기</span></button>}</div>
    <span className="fixed">{view.chart_analysis.status} · 원본 자료 {view.files.length}개</span></footer>
}
