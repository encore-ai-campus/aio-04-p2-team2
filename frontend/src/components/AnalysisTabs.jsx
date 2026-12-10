export const ANALYSIS_SECTIONS = ['타임밴드', '사고 경위 맵', '과실비율 추정', '계산표·추정 손해액']

export default function AnalysisTabs({ active, onChange }) {
  return <nav className="analysis-tabs" aria-label="분석 결과 종류">{ANALYSIS_SECTIONS.map(name =>
    <button key={name} type="button" className="analysis-tab" aria-current={active === name ? 'page' : undefined} onClick={() => onChange(name)}>{name}</button>
  )}</nav>
}
