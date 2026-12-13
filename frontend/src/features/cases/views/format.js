export const won = value => value == null ? '미입력' : Number(value).toLocaleString('ko-KR') + '원'

// 사건번호는 데이터를 만든 날 기준(예: 20261213-00001)이라 사고일을 고쳐도 바뀌지 않는다.
export function caseNumberForAccidentDate(item) {
  return item.case_number
}

export const shiftDate = (iso, days) => {
  const date = new Date(`${iso}T12:00:00Z`)
  date.setUTCDate(date.getUTCDate() + days)
  return date.toISOString().slice(0, 10)
}
