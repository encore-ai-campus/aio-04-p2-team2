export const won = value => value == null ? '미입력' : Number(value).toLocaleString('ko-KR') + '원'

export const shiftDate = (iso, days) => {
  const date = new Date(`${iso}T12:00:00Z`)
  date.setUTCDate(date.getUTCDate() + days)
  return date.toISOString().slice(0, 10)
}
