// [다시 만들기] 뒤 이전 초안과 새 초안 비교 한 줄 (분석 담당 파일). 비교는 서버 프로그램(draft_compare.py)이 한다.
// 같으면 "이전 초안과 같습니다.", 다르면 개수와 달라진 줄을 이전 것과 나란히 보여 준다.
export const AGAIN = '자료가 바뀌었습니다. 맨 위 [AI 결과 만들기]의 [다시 만들기]를 눌러 주세요.'
export const NOT_YET = '맨 위 [AI 결과 만들기]를 누르면 결과가 만들어집니다.'

export default function CompareNote({ compare }) {
  if (!compare) return null
  if (compare.same) return <p className="sub" role="status"><span className="badge conf">이전 결과와 같음</span> {compare.text}</p>
  return <div role="status">
    <p className="warn"><span className="badge diff">이전 결과와 다름</span> {compare.text}</p>
    <table><thead><tr><th>이전 결과에만 있음 (없어짐)</th><th>새 결과에만 있음 (새로 생김)</th></tr></thead><tbody>
      {Array.from({ length: Math.max(compare.removed.length, compare.added.length) }, (_, k) =>
        <tr key={k}><td className="sub">{compare.removed[k] || ''}</td><td>{compare.added[k] || ''}</td></tr>)}
    </tbody></table>
  </div>
}
