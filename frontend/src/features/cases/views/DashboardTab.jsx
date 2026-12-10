const Badge = ({ children }) => <span className="badge">{children}</span>

export default function DashboardTab({ item, view, onInput, onMaterials, readOnly = false }) {
  const { input, files, checks, chart_analysis: analysis } = view
  const next = !input.statement ? '사건 정보에서 수정을 눌러 사고 경위를 입력해 주세요.' : !analysis.selected_chart_no ? '사건 정보에서 사고유형을 선택해 주세요.' : analysis.recommendations.length ? '자료 추천에서 필요한 자료를 확보해 주세요.' : '분석 결과와 원본 자료를 대조해 주세요.'
  return <>
    <section className="card"><div className="row"><div><span className="landing-kicker">사건 작업 현황</span><h2>{item.title}</h2><p>사고일 {item.accident_date} · 원본 자료 {files.length}개 · 입력된 사고 경위 {input.statement ? '있음' : '없음'}</p></div><Badge>{view.status}</Badge></div>
      {!readOnly && <><p className="fixed">다음 작업: {next}</p><div className="created-actions"><button className="solid-button" onClick={onInput}>사건 정보·유형 선택</button><button className="pick cmbtn" onClick={onMaterials}>자료 추천</button></div></>}</section>
    <section><h2>확인할 곳 {checks.length}개</h2>{checks.length ? <div className="grid">{checks.map(row => <div className="card" key={row.title}><div className="row"><strong>{row.title}</strong><Badge>{row.badge}</Badge></div><div className="big">{row.headline}</div><p>{row.body}</p><p className="sub">출처: {row.source}</p></div>)}</div> : <div className="card">입력된 시각·날짜·금액이 없어 대조 결과가 없습니다.</div>}</section>
  </>
}
