// 화면에 보일 도표 번호. 앱 안에서는 기준표 옛 번호(245 등)를 쓰고, 사용자에게는 지금 번호(차42-1 등)를 보인다.
// 서버가 선택지마다 display_no를 붙여 주므로 그 값을 쓴다.
export const shownChartNo = (options, chartNo) => chartNo === 'other' ? ''
  : options?.find(option => option.chart_no === chartNo)?.display_no || chartNo
