import { useEffect, useState } from 'react'
import CarLoader from './CarLoader.jsx'

export const COMMUNITY_TAB = '사고해결방'
const SHARED_SECTIONS = ['와글와글', '자료공유', 'Q&A', '기타']
const EXAMPLE_POSTS = [
  { section: '와글와글', title: '사고 당시 기억을 정리하고 있어요', text: '처음 겪는 접촉 사고라 정신이 없었어요. 사고 당시 기억나는 내용을 시간순으로 천천히 적어보고 있어요.' },
  { section: '와글와글', title: '정비소에서 연락이 왔어요', text: '정비소에서 연락이 왔어요. 수리 일정이 잡히면 진행 상황을 여기에 정리해두려고요.' },
  { section: '자료공유', title: '사고 자료 체크리스트', text: '사고 자료 체크리스트를 정리해봤어요. 현장 사진, 블랙박스 영상, 보험 접수 문자, 수리 견적서 순으로 확인하고 있어요.' },
  { section: 'Q&A', title: '블랙박스에 찍힌 시각이 달라요', text: '블랙박스 화면에 찍힌 시각과 제가 기억하는 사고 시각이 조금 달라요. 두 시각을 어떻게 기록해두면 좋을까요?' },
  { section: 'Q&A', title: '수리 견적서 두 장을 어떻게 비교하나요?', text: '수리 견적서를 두 곳에서 받았는데 항목 이름이 달라요. 어떤 순서로 비교해보면 좋을까요?' },
  { section: '기타', title: '보험사와 통화하기 전에 확인할 내용', text: '보험사와 다시 통화할 때 물어볼 내용을 적어뒀어요. 접수 진행 상황, 추가로 필요한 자료, 다음 연락 일정입니다.' },
]

function sectionLabel(section) {
  return section === '와글와글' ? '자유게시판' : section
}

async function request(path, options) {
  const response = await fetch(path, options)
  const body = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(body.detail || '게시판 요청에 실패했습니다.')
  return body
}

function postJson(path, body) {
  return request(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

const dateFormat = new Intl.DateTimeFormat('ko-KR', { dateStyle: 'short', timeStyle: 'short' })

function PostTime({ at }) {
  return <time dateTime={at}>{dateFormat.format(new Date(at))}</time>
}

function BangComments({ path, count, maxText }) {
  const [comments, setComments] = useState(null)
  const [loadError, setLoadError] = useState('')
  const [text, setText] = useState('')
  const [writeError, setWriteError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    setLoadError('')
    request(path, { signal: controller.signal }).then(body => {
      if (!controller.signal.aborted) setComments(body.comments)
    }).catch(error => {
      if (!controller.signal.aborted) setLoadError(error.message)
    })
    return () => controller.abort()
  }, [path])

  async function submit(event) {
    event.preventDefault()
    if (busy || !text.trim()) return
    setBusy(true)
    setWriteError('')
    try {
      const comment = await postJson(path, { text: text.trim() })
      setComments(current => [...current, comment])
      setText('')
    } catch (error) {
      setWriteError(error.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="community-comments" aria-label="댓글">
      <h3>댓글 {comments?.length ?? count}개</h3>
      {loadError ? <p className="warn" role="alert">{loadError}</p>
        : comments === null ? <p className="sub" role="status">댓글 불러오는 중…</p>
        : <>
          {comments.length === 0 ? <p className="sub">아직 댓글이 없습니다.</p>
            : <ul className="community-comment-list">
              {comments.map(comment => (
                <li key={comment.id}>
                  <p>{comment.text}</p>
                  <span className="sub"><PostTime at={comment.at} /></span>
                </li>
              ))}
            </ul>}
          {maxText && (
            <form className="community-comment-form" onSubmit={submit}>
              <label>댓글
                <textarea className="bangbox" rows={2} maxLength={maxText} value={text} disabled={busy}
                  onChange={event => setText(event.target.value)} required />
              </label>
              {writeError && <p className="warn" role="alert">{writeError}</p>}
              <button type="submit" className="solid-button" disabled={busy || !text.trim()}>
                {busy ? '등록 중…' : '댓글 등록'}
              </button>
            </form>
          )}
        </>}
    </section>
  )
}

function BangPost({ post, base, maxText }) {
  const [visited, setVisited] = useState(false)

  return (
    <li>
      <details className="community-post" onToggle={event => {
        if (event.currentTarget.open) setVisited(true)
      }}>
        <summary>{post.title}</summary>
        {visited && (
          <div className="community-post-detail">
            <div className="community-post-meta sub">
              <span className="community-category">{sectionLabel(post.section)}</span>
              {post.label === '예시 글' ? <span>예시 글</span> : <PostTime at={post.at} />}
            </div>
            <p>{post.text}</p>
            {post.id && <BangComments path={`${base}/${post.id}/comments`} count={post.comment_count} maxText={maxText} />}
          </div>
        )}
      </details>
    </li>
  )
}

export default function Bang({ caseId, caseTitle, token }) {
  const readOnly = Boolean(token)
  const base = readOnly
    ? `/api/shared/${encodeURIComponent(token)}/bang`
    : `/api/cases/${encodeURIComponent(caseId)}/bang`
  const [meta, setMeta] = useState(null)
  const [section, setSection] = useState('')
  const [posts, setPosts] = useState(null)
  const [draft, setDraft] = useState(null)
  const [revision, setRevision] = useState(0)
  const [loadError, setLoadError] = useState('')
  const [writeError, setWriteError] = useState('')
  const [busy, setBusy] = useState(false)
  const sections = readOnly ? SHARED_SECTIONS : meta?.sections
  const populatedSections = new Set(posts?.map(post => post.section))
  const visiblePosts = posts && [...posts, ...EXAMPLE_POSTS
    .filter(example => sections.includes(example.section) && (!section || section === example.section)
      && !populatedSections.has(example.section))
    .map(example => ({ ...example, label: '예시 글' }))]

  useEffect(() => {
    if (readOnly) return
    const controller = new AbortController()
    request(base, { signal: controller.signal }).then(setMeta).catch(error => {
      if (!controller.signal.aborted) setLoadError(error.message)
    })
    return () => controller.abort()
  }, [base, readOnly])

  useEffect(() => {
    if (!sections) return
    const controller = new AbortController()
    setPosts(null)
    setLoadError('')
    const selectedSections = section ? [section] : sections
    Promise.all(selectedSections.map(async name => {
      const body = await request(`${base}/${encodeURIComponent(name)}`, { signal: controller.signal })
      return body.posts.map(post => ({ ...post, section: name }))
    })).then(groups => {
      if (!controller.signal.aborted) {
        setPosts(groups.flat().sort((first, second) => second.id - first.id))
      }
    }).catch(error => {
      if (!controller.signal.aborted) setLoadError(error.message)
    })
    return () => controller.abort()
  }, [base, section, sections, revision])

  async function submit(event) {
    event.preventDefault()
    if (busy || !draft.title.trim() || !draft.text.trim()) return
    setBusy(true)
    setWriteError('')
    try {
      await postJson(`${base}/${encodeURIComponent(draft.section)}`, { title: draft.title, text: draft.text })
      setSection(draft.section)
      setRevision(value => value + 1)
      setDraft(null)
    } catch (error) {
      setWriteError(error.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="card community-board" aria-labelledby="community-title">
      <div className="community-heading">
        <div>
          <h2 id="community-title">{COMMUNITY_TAB}</h2>
          <p className="sub">{caseTitle} · {readOnly ? '읽기 전용' : '사건 커뮤니티'}</p>
        </div>
        {meta && !draft && <button type="button" className="solid-button" onClick={() => {
          setWriteError('')
          setDraft({ section: section || sections[0], title: '', text: '' })
        }}>글쓰기</button>}
      </div>
      <details className="community-notice">
        <summary>공지사항 · 게시판 이용 안내</summary>
        <ul>
          <li>실명, 연락처, 차량번호, 보험 접수번호는 가려 주세요. 사진과 영상에 찍힌 다른 사람의 얼굴과 차량번호도 확인해 주세요.</li>
          <li>직접 확인한 사실과 추측을 구분해 주세요. 시간이 확실하지 않으면 ‘오후 3시쯤’처럼 적어 주세요.</li>
          <li>상대방의 신상을 공개하거나 비난하는 표현을 피하고, 사고 상황과 궁금한 점을 중심으로 적어 주세요.</li>
          <li>경험담과 진행 상황은 자유게시판, 참고 자료와 체크리스트는 자료공유, 질문은 Q&amp;A에 올려 주세요.</li>
        </ul>
        {meta && <p className="sub">{meta.notice}</p>}
      </details>
      <div className="community-layout">
        {sections && (
          <div className="community-filters" role="group" aria-label="게시글 분류">
            <button type="button" aria-pressed={!section} onClick={() => setSection('')}>전체 글</button>
            {sections.map(name => (
              <button key={name} type="button" aria-pressed={section === name}
                onClick={() => setSection(name)}>{sectionLabel(name)}</button>
            ))}
          </div>
        )}

        <div>
          {draft && (
            <form className="community-compose" onSubmit={submit}>
              <label>분류
                <select className="created-select" value={draft.section} disabled={busy}
                  onChange={event => setDraft({ ...draft, section: event.target.value })}>
                  {sections.map(name => <option key={name} value={name}>{sectionLabel(name)}</option>)}
                </select>
              </label>
              <label>제목
                <input className="bangbox" type="text" maxLength={meta.max_title} value={draft.title} disabled={busy}
                  onChange={event => setDraft({ ...draft, title: event.target.value })} required />
              </label>
              <label>본문
                <textarea className="bangbox" rows={4} maxLength={meta.max_text} value={draft.text} disabled={busy}
                  onChange={event => setDraft({ ...draft, text: event.target.value })} required />
              </label>
              {writeError && <p className="warn" role="alert">{writeError}</p>}
              <div className="community-heading">
                <span className="sub">{draft.text.length} / {meta.max_text}자</span>
                <div>
                  <button type="button" className="pick cmbtn" disabled={busy} onClick={() => setDraft(null)}>취소</button>
                  <button type="submit" className="solid-button" disabled={busy || !draft.title.trim() || !draft.text.trim()}>
                    {busy ? '등록 중…' : '등록'}
                  </button>
                </div>
              </div>
            </form>
          )}

          {loadError ? <p className="warn" role="alert">{loadError}</p>
            : posts === null ? <CarLoader label="사고해결방 게시글을 불러오는 중" />
            : visiblePosts.length === 0 ? <p className="community-empty sub">게시글이 없습니다.</p>
            : <ul className="community-posts" aria-label="게시글 목록">
              {visiblePosts.map((post, index) => (
                <BangPost key={post.id ?? `example-${post.section}-${index}`} post={post}
                  base={base} maxText={meta?.max_text} />
              ))}
            </ul>}
        </div>
      </div>
    </section>
  )
}
