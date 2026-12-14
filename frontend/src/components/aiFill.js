import { pickDialog } from './ui.jsx'

// AI로 읽은 값을 입력칸에 넣는 공통 규칙 (사고 내용 '서류로 채우기', 수리견적서 [AI로 채우기]가 함께 쓴다)
// 1) 빈 칸은 AI 값으로 채운다
// 2) 이미 적은 값과 다르면 체크박스 창에서 바꿀 항목만 고르게 한다
// 3) 같으면 그대로 두고, 끝나면 채운·바꾼·그대로 둔·같은 항목을 줄 글로 돌려준다
//
// fields: [{ key, label, now, next, show?(값→창에 보일 글), has?(값이 있는지), same?(두 값이 같은지), group?(같은 항목 줄에서 묶어 셀 이름), checked?(창에서 처음 체크 여부, 기본 true), remove?(있으면 '지운 항목'으로 안내) }]
// apply(list): 고른 항목들의 next 값을 실제 입력칸에 넣는다
// split: 서류끼리 값이 갈려 사람이 골라야 하는 항목 [{ key, label, now, choices:[{ value, label }], show? }]
// cancelled(): 창을 띄운 사이 화면이 닫혔으면 true
// notes: 결과 안내에 덧붙일 줄
// everything: 창에 [모두 바꾸기](파일 내용으로 모두 바꿈)를 더한다. { note?(창에 보일 한 줄), apply?(모두 바꾸기, 없으면 다른 항목을 모두 바꿈), summary?(결과 안내에 쓸 이름), keepNotes? }
// done: 바뀐 항목이 있을 때 맨 끝에 붙일 안내
const filledValue = value => (Array.isArray(value) ? value.length > 0 : String(value ?? '').trim() !== '')
const sameValue = (a, b) => JSON.stringify(a ?? '') === JSON.stringify(b ?? '')

export async function fillFromAi(fields, apply, { split = [], notes = [], cancelled = () => false, done = '', everything = {}, showEverything = true } = {}) {
  const read = fields.map(field => ({ has: filledValue, same: sameValue, show: String, ...field })).filter(field => field.has(field.next))
  const filled = read.filter(field => !field.has(field.now))
  const same = read.filter(field => field.has(field.now) && field.same(field.now, field.next))
  const overwrite = read.filter(field => field.has(field.now) && !field.same(field.now, field.next))
  if (filled.length) apply(filled)
  let replaced = [], selectedSplit = [], all = false
  if (overwrite.length || split.length) {
    const picked = await pickDialog({
      title: split.length
        ? `확인할 차이 ${overwrite.length + split.length}개 · AI 값으로 바꿀 항목을 고르세요`
        : `입력한 값과 다른 항목 ${overwrite.length}개 · AI 값으로 바꿀 항목을 고르세요`,
      items: [
        ...overwrite.map(field => ({ id: field.key, label: field.label, from: field.show(field.now), to: field.show(field.next), checked: field.checked !== false })),
        ...split.map(field => ({ id: field.key, label: field.label, from: field.show?.(field.now) || '입력 전',
          options: field.choices, checked: false })),
      ],
      action: n => `선택 ${n}개 바꾸기`, cancel: '그대로 두기',
      everything: showEverything ? { label: '모두 바꾸기', note: everything.note } : null,
    })
    if (cancelled()) return null
    all = Boolean(picked.everything)
    replaced = overwrite.filter(field => picked.includes(field.key))
    selectedSplit = split.filter(field => picked.includes(field.key) && picked.values?.[field.key])
      .map(field => ({ ...field, next: picked.values[field.key] }))
    if (all && everything.apply && !split.length) everything.apply()
    else if (replaced.length || selectedSplit.length) apply([...replaced, ...selectedSplit])
  }
  // 같은 항목 줄은 group이 있으면 '수리 항목 5개'처럼 묶어 센다(줄마다 이름을 다 늘어놓지 않게)
  const names = (list, collapse = false) => {
    if (!collapse) return list.map(field => field.label).join(', ')
    const groups = new Map()
    for (const field of list) { const name = field.group || field.label; groups.set(name, (groups.get(name) || 0) + 1) }
    return [...groups].map(([name, count]) => (count > 1 ? `${name} ${count}개` : name)).join(', ')
  }
  const kept = overwrite.filter(field => !replaced.includes(field))
  const changed = filled.length + replaced.length + selectedSplit.length > 0
  const lines = []
  if (filled.length) lines.push(`채운 항목 ${filled.length}개: ${names(filled)}`)
  if (all) lines.push(`파일 내용으로 모두 바꿈: ${everything.summary || names([...replaced, ...selectedSplit])}`)
  else {
    const changedRows = [...replaced, ...selectedSplit].filter(field => field.remove === undefined), removed = replaced.filter(field => field.remove !== undefined)
    if (changedRows.length) lines.push(`AI 값으로 바꾼 항목 ${changedRows.length}개: ${names(changedRows)}`)
    if (removed.length) lines.push(`지운 항목 ${removed.length}개: ${names(removed)}`)
  }
  if (kept.length) lines.push(`그대로 둔 항목 ${kept.length}개: ${names(kept)}`)
  if (same.length && !all) lines.push(filled.length || overwrite.length || split.length
    ? `현재 내용과 같은 항목 ${same.length}개: ${names(same, true)}`
    : '파일에서 읽은 내용이 현재 내용과 같습니다. 바뀐 항목이 없습니다.')
  const unresolved = split.filter(field => !selectedSplit.some(selected => selected.key === field.key))
  if (unresolved.length) lines.push(`서류마다 값이 다른 항목 ${unresolved.length}개: ${names(unresolved)} · 아래에서 골라 주세요`)
  if (!all || everything.keepNotes) lines.push(...notes)
  if (changed && done) lines.push(done)
  return { lines, changed }
}

// 외부 AI 전송 고정 안내 (확인창 없이 버튼 옆에 늘 보인다. 서류로 채우기·견적서·AI 결과 만들기가 같은 말투를 쓴다)
export const SEND_NOTICE = '[AI로 채우기]를 누르면 원본(개인정보 포함)이 분석을 위해 OpenAI로 전송됩니다.'
