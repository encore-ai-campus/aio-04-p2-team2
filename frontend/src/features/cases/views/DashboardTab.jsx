const Badge = ({ children }) => <span className="badge">{children}</span>

export default function DashboardTab({ item, view, onInput, onMaterials, readOnly = false }) {
  const { input, files, checks, chart_analysis: analysis } = view
  const next = !input.statement ? '사건 정보에서 수정을 눌러 사고 경위를 입력해 주세요.' : !analysis.selected_chart_no ? '사건 정보에서 사고유형을 선택해 주세요.' : analysis.recommendations.length ? '자료 추천에서 필요한 자료를 확보해 주세요.' : '분석 결과와 원본 자료를 대조해 주세요.'
  return <>
    <section className="card"><div className="row"><div><h2>작업 현황</h2><p>사고일 {item.accident_date} · 원본 자료 {files.length}개 · 입력된 사고 경위 {input.statement ? '있음' : '없음'}</p></div><Badge>{view.status}</Badge></div>
      {!readOnly && <div className="card-head" style={{ marginTop: 16, paddingTop: 16, borderTop: '1px solid var(--line)' }}><p className="fixed" style={{ margin: 0 }}>다음 작업: {next}</p>
        <div className="card-actions"><button className="cmbtn" onClick={onMaterials}>자료 추천</button><button className="solid-button" onClick={onInput}>{!input.statement ? '사고 경위 입력하기' : !analysis.selected_chart_no ? '사고유형 선택하기' : '사건 정보 보기'}</button></div></div>}</section>
    <section><h2>확인할 곳 {checks.length}개</h2>{checks.length ? <div className="grid">{checks.map(row => <div className="card" key={row.title}><div className="row"><strong>{row.title}</strong><Badge>{row.badge}</Badge></div><div className="big">{row.headline}</div><p>{row.body}</p><p className="sub">출처: {row.source}</p></div>)}</div> : <div className="card empty-state"><p>사고 시각·견적 금액을 입력하면 자료끼리 맞는지 대조한 결과가 여기에 생깁니다.</p></div>}</section>
  </>
}
