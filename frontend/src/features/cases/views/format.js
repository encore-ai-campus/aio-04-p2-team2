export const won = value => value == null ? '미입력' : Number(value).toLocaleString('ko-KR') + '원'

export function caseNumberForAccidentDate(item, accidentDate = item.accident_date) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(accidentDate || '')) return item.case_number
  const suffix = item.id?.replace(/^CASE-/, '') || item.case_number?.split('-').slice(1).join('-')
  return suffix ? `${accidentDate.replaceAll('-', '')}-${suffix}` : item.case_number
}

export const shiftDate = (iso, days) => {
  const date = new Date(`${iso}T12:00:00Z`)
  date.setUTCDate(date.getUTCDate() + days)
  return date.toISOString().slice(0, 10)
}
