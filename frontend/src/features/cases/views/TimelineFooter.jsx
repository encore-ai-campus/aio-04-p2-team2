export default function TimelineFooter({ view, selected, onTimeline, onInput }) {
  // 입력값(사고일·사고 시각·견적일)과 [타임밴드]에서 확인한 자료 시점
  const timeline = view.timeline
  return <footer className="band" aria-label="사건 타임라인"><div className="tb" role="group" aria-label="하단 타임라인">{timeline.length ? timeline.map(row =>
      <button key={row.no} className="dot" onClick={() => onTimeline(row.no)} aria-label={`${row.no}. ${row.title} ${row.when} ${row.clock}`}><span className={'pt' + (selected === row.no ? ' ok' : '')} /><span className="lb">{row.title}</span><span className="sub">{row.when} {row.clock}</span></button>) : <button className="dot" onClick={onInput}><span className="pt" /><span className="lb">시간 정보 없음 · 사건 정보 보기</span></button>}</div>
    <span className="fixed">{view.chart_analysis.status} · 원본 자료 {view.files.length}개</span></footer>
}
