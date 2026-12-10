// [사고 경위 맵] 가운데 원반의 사고 그림 (분석 담당 파일). 좌표·회전은 서버(scene_layout.py)가 계산해 주고, 여기서는 그리기만 한다.
// 화면 위쪽이 진북이다(방위를 모르면 "방위 미확인"). 도로 모양과 배치는 기준표 도표 구도를 단순 도형으로 새로 그린 것이다.
const X = 500, Y = 350
const pts = list => list.map(([x, y]) => `${X + x},${Y + y}`).join(' ')
const FILL = { road: '#3B5486', shoulder: '#2C416B', stall: '#2C416B' }

export default function SceneDisc({ c, scene }) {
  const [ix, iy] = scene.impact
  return (
    <g transform={`translate(${c[0]} ${c[1]}) scale(0.95) translate(-500 -350)`}>
      <defs>
        <clipPath id="scene-clip"><circle cx={X} cy={Y} r="100" /></clipPath>
        <marker id="scene-arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M0,0 L10,5 L0,10 z" fill="#FDE68A" /></marker>
      </defs>
      <circle cx={X} cy={Y} r="105" fill="#06236B" />
      <g clipPath="url(#scene-clip)">
        {scene.roads.map((road, k) => <polygon key={k} points={pts(road.points)} fill={FILL[road.kind] || FILL.road} stroke={road.kind === 'stall' ? '#C9DBF5' : 'none'} strokeWidth="0.8" />)}
        {scene.lines.map((line, k) => <polyline key={k} points={pts(line.points)} fill="none" stroke="#C9DBF5" strokeWidth="1" strokeDasharray="5 4" />)}
        {scene.vehicles.filter(v => v.path.length).map(v => <polyline key={v.role + '-path'} points={pts(v.path)} fill="none" stroke="#FDE68A" strokeWidth="2" strokeDasharray="4 3" markerEnd="url(#scene-arrow)" />)}
        {scene.vehicles.map(v => <g key={v.role} transform={`translate(${X + v.at[0]} ${Y + v.at[1]}) rotate(${v.face})`}>
          <rect x="-6" y="-11" width="12" height="22" rx="3" fill={v.role === 'A' ? '#fff' : '#BFDBFE'} stroke="#111827" strokeWidth="1.2" />
          <polygon points="0,-11 -4,-5 4,-5" fill="#111827" /></g>)}
        <g stroke="#F87171" strokeWidth="3" strokeLinecap="round">
          <line x1={X + ix - 6} y1={Y + iy - 6} x2={X + ix + 6} y2={Y + iy + 6} /><line x1={X + ix - 6} y1={Y + iy + 6} x2={X + ix + 6} y2={Y + iy - 6} /></g>
      </g>
      {scene.vehicles.map(v => <text key={v.role + '-label'} x={X + v.at[0]} y={Y + v.at[1] + (v.at[1] > 30 ? -16 : 24)} textAnchor="middle" fontSize="11" fontWeight="700"
        fill="#fff" stroke="#06236B" strokeWidth="3" paintOrder="stroke">{v.label}</text>)}
      <text x="500" y="239" textAnchor="middle" fontSize="11" fontWeight="700" fill="#06236B" stroke="#fff" strokeWidth="3" paintOrder="stroke">{scene.north_known ? '▲ 진북' : '방위 미확인'}</text>
    </g>
  )
}
