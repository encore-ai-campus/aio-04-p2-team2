import { useEffect, useRef, useState } from 'react'
import CarLoader from './CarLoader.jsx'

export const COMMUNITY_TAB = '사고해결방'
const SHARED_SECTIONS = ['와글와글', '자료공유', 'Q&A']
const EXAMPLE_POSTS = [
  { section: '와글와글', title: '사고 당시 기억을 정리하고 있어요', text: '처음 겪는 접촉 사고라 정신이 없었어요. 사고 당시 기억나는 내용을 시간순으로 천천히 적어보고 있어요.' },
  { section: '와글와글', title: '정비소에서 연락이 왔어요', text: '정비소에서 연락이 왔어요. 수리 일정이 잡히면 진행 상황을 여기에 정리해두려고요.' },
  { section: '자료공유', title: '사고 자료 체크리스트', text: '사고 자료 체크리스트를 정리해봤어요. 현장 사진, 블랙박스 영상, 보험 접수 문자, 수리 견적서 순으로 확인하고 있어요.' },
  { section: 'Q&A', title: '블랙박스에 찍힌 시각이 달라요', text: '블랙박스 화면에 찍힌 시각과 제가 기억하는 사고 시각이 조금 달라요. 두 시각을 어떻게 기록해두면 좋을까요?' },
  { section: 'Q&A', title: '수리 견적서 두 장을 어떻게 비교하나요?', text: '수리 견적서를 두 곳에서 받았는데 항목 이름이 달라요. 어떤 순서로 비교해보면 좋을까요?' },
  { section: '와글와글', title: '보험사와 통화하기 전에 확인할 내용', text: '보험사와 다시 통화할 때 물어볼 내용을 적어뒀어요. 접수 진행 상황, 추가로 필요한 자료, 다음 연락 일정입니다.' },
]

function sectionLabel(section) {
  return section === '와글와글' ? '자유게시판' : section
}

async function request(path, options) {
  const response = await fetch(path, options)
  if (response.status === 204) return
  const body = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(body.detail || '게시판 요청에 실패했습니다.')
  return body
}

function sendJson(path, body, method = 'POST') {
  return request(path, {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

const dateFormat = new Intl.DateTimeFormat('ko-KR', { dateStyle: 'short', timeStyle: 'short' })
const dateOnlyFormat = new Intl.DateTimeFormat('ko-KR', { dateStyle: 'medium' })

function PostTime({ at, editedAt, dateOnly = false }) {
  const timestamp = editedAt || at
  const formatter = dateOnly && !editedAt ? dateOnlyFormat : dateFormat
  return (
    <span className="community-activity-time">
      <time dateTime={timestamp}>{formatter.format(new Date(timestamp))}</time>
      {editedAt && <span className="community-edited">수정됨</span>}
    </span>
  )
}

function ActionsMenu({ label, busy, onEdit, onDelete }) {
  if (!onEdit && !onDelete) return null
  return (
    <details className="community-action-menu" name="community-action-menu">
      <summary aria-label={label}>⋮</summary>
      <div className="community-action-options">
        {onEdit && <button type="button" disabled={busy} onClick={onEdit}>수정</button>}
        {onDelete && <button type="button" className="community-action-delete" disabled={busy}
          onClick={onDelete}>삭제</button>}
      </div>
    </details>
  )
}

function CommentEditor({ label, text, maxText, busy, error, action, onChange, onSubmit, onCancel }) {
  return (
    <form className="community-comment-form" onSubmit={onSubmit}>
      <label>{label}
        <textarea className="bangbox" rows={2} maxLength={maxText} value={text} disabled={busy}
          onChange={event => onChange(event.target.value)} required />
      </label>
      {error && <p className="warn" role="alert">{error}</p>}
      <div className="community-comment-actions">
        {onCancel && <button type="button" className="pick cmbtn" disabled={busy} onClick={onCancel}>취소</button>}
        <button type="submit" className="solid-button" disabled={busy || !text.trim()}>
          {busy ? '저장 중…' : action}
        </button>
      </div>
    </form>
  )
}

function BangComments({ path, count, maxText, onCountChange }) {
  const [comments, setComments] = useState(null)
  const [loadError, setLoadError] = useState('')
  const [text, setText] = useState('')
  const [writeError, setWriteError] = useState('')
  const [busy, setBusy] = useState(false)
  const [draft, setDraft] = useState(null)
  const [deleteError, setDeleteError] = useState(null)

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
    const content = (draft?.text ?? text).trim()
    if (busy || !content) return
    setBusy(true)
    setWriteError('')
    try {
      if (draft?.kind === 'edit') {
        const updated = await sendJson(`${path}/${draft.id}`, { text: content }, 'PATCH')
        setComments(current => current.map(comment => comment.id === draft.id ? { ...comment, ...updated } : comment))
      } else {
        const comment = await sendJson(path, { text: content, parent_id: draft?.id })
        setComments(current => [...current, comment])
        onCountChange(comments.length + 1)
        if (!draft) setText('')
      }
      setDraft(null)
    } catch (error) {
      setWriteError(error.message)
    } finally {
      setBusy(false)
    }
  }

  async function deleteComment(commentId) {
    if (busy || !window.confirm('이 댓글을 삭제할까요? 삭제 후에는 복구할 수 없습니다.')) return
    setBusy(true)
    setDeleteError(null)
    try {
      await request(`${path}/${commentId}`, { method: 'DELETE' })
      setComments(current => current
        .filter(comment => comment.id !== commentId)
        .map(comment => comment.parent_id === commentId ? { ...comment, parent_id: null } : comment))
      onCountChange(comments.length - 1)
    } catch (error) {
      setDeleteError({ id: commentId, message: error.message })
    } finally {
      setBusy(false)
    }
  }

  function openDraft(kind, comment) {
    setWriteError('')
    setDeleteError(null)
    setDraft({ kind, id: comment.id, text: kind === 'edit' ? comment.text : '' })
  }

  function cancelDraft() {
    setWriteError('')
    setDraft(null)
  }

  const rootComments = []
  const replies = new Map()
  for (const comment of comments ?? []) {
    if (comment.parent_id) {
      if (!replies.has(comment.parent_id)) replies.set(comment.parent_id, [])
      replies.get(comment.parent_id).push(comment)
    } else {
      rootComments.push(comment)
    }
  }

  function commentEditor(label, action) {
    return <CommentEditor label={label} action={action} text={draft.text} maxText={maxText} busy={busy}
      error={writeError} onChange={value => setDraft({ ...draft, text: value })} onSubmit={submit} onCancel={cancelDraft} />
  }

  function renderComment(comment) {
    const author = comment.author_name || '작성자 미상'
    const isEditing = draft?.kind === 'edit' && draft.id === comment.id
    return (
      <article className="community-comment">
        <span className="community-comment-avatar" aria-hidden="true">
          {comment.author_name ? Array.from(comment.author_name)[0].toUpperCase() : '?'}
        </span>
        <div className="community-comment-content">
          <strong className="community-author">{author}</strong>
          {isEditing ? commentEditor('댓글 수정', '저장') : <>
            <p>{comment.text}</p>
            <div className="community-comment-meta sub">
              <PostTime at={comment.at} editedAt={comment.edited_at} />
              {maxText && !comment.parent_id && !draft && (
                <button type="button" className="community-reply-button" disabled={busy}
                  onClick={() => openDraft('reply', comment)}>답글</button>
              )}
            </div>
          </>}
          {deleteError?.id === comment.id && <p className="warn" role="alert">{deleteError.message}</p>}
        </div>
        {maxText && !draft && (
          <ActionsMenu label="댓글 메뉴" busy={busy}
            onEdit={comment.can_edit ? () => openDraft('edit', comment) : undefined}
            onDelete={comment.can_delete ? () => deleteComment(comment.id) : undefined} />
        )}
      </article>
    )
  }

  return (
    <section className="community-comments" aria-label="댓글">
      <h3>댓글 {comments?.length ?? count}개</h3>
      {loadError ? <p className="warn" role="alert">{loadError}</p>
        : comments === null ? <p className="sub" role="status">댓글 불러오는 중…</p>
        : <>
          {comments.length === 0 ? <p className="sub">아직 댓글이 없습니다.</p>
            : <ul className="community-comment-list">
              {rootComments.map(comment => (
                <li key={comment.id}>
                  {renderComment(comment)}
                  {replies.has(comment.id) && (
                    <ul className="community-replies" aria-label="답글 목록">
                      {replies.get(comment.id).map(reply => <li key={reply.id}>{renderComment(reply)}</li>)}
                    </ul>
                  )}
                  {draft?.kind === 'reply' && draft.id === comment.id && (
                    <div className="community-reply-form">{commentEditor('답글', '답글 등록')}</div>
                  )}
                </li>
              ))}
            </ul>}
          {maxText && !draft && <CommentEditor label="댓글" action="댓글 등록" text={text} maxText={maxText}
            busy={busy} error={writeError} onChange={setText} onSubmit={submit} />}
        </>}
    </section>
  )
}

function BackButton({ onClick, disabled, label = '목록으로 돌아가기' }) {
  return (
    <button type="button" className="community-back" aria-label={label}
      onClick={onClick} disabled={disabled}>
      <span aria-hidden="true">←</span>
    </button>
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
  const [openedPost, setOpenedPost] = useState(null)
  const [revision, setRevision] = useState(0)
  const [loadError, setLoadError] = useState('')
  const [writeError, setWriteError] = useState('')
  const [busy, setBusy] = useState(false)
  const heading = useRef(null)
  const [deleteError, setDeleteError] = useState('')
  const screen = draft ? 'form' : openedPost ? 'post' : 'list'
  const sections = readOnly ? SHARED_SECTIONS : meta?.sections
  const populatedSections = new Set(posts?.map(post => post.section))
  const visiblePosts = posts && [...posts, ...EXAMPLE_POSTS
    .filter(example => sections.includes(example.section) && (!section || section === example.section)
      && !populatedSections.has(example.section))
    .map(example => ({
      ...example, label: '예시 글', author_name: '예시 사용자', at: '2026-12-08T03:00:00Z', comment_count: 0,
    }))]

  useEffect(() => { heading.current?.focus() }, [screen])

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
      const content = { title: draft.title, text: draft.text }
      if (openedPost) {
        const updated = await sendJson(`${base}/${openedPost.id}`, content, 'PATCH')
        setPosts(current => current.map(post => post.id === openedPost.id ? { ...post, ...updated } : post))
        setOpenedPost({ ...openedPost, ...updated })
      } else {
        await sendJson(`${base}/${encodeURIComponent(draft.section)}`, content)
        setSection(draft.section)
        setRevision(value => value + 1)
      }
      setDraft(null)
    } catch (error) {
      setWriteError(error.message)
    } finally {
      setBusy(false)
    }
  }

  async function deletePost() {
    if (busy || !window.confirm('이 게시글과 댓글을 삭제할까요? 삭제 후에는 복구할 수 없습니다.')) return
    setBusy(true)
    setDeleteError('')
    try {
      await request(`${base}/${openedPost.id}`, { method: 'DELETE' })
      setPosts(current => current.filter(post => post.id !== openedPost.id))
      setOpenedPost(null)
    } catch (error) {
      setDeleteError(error.message)
    } finally {
      setBusy(false)
    }
  }

  if (openedPost && !draft) {
    return (
      <section className="card community-board" aria-labelledby="community-title">
        <div className="community-screen-heading">
          <BackButton onClick={() => setOpenedPost(null)} disabled={busy} />
          <h2 id="community-title" ref={heading} tabIndex={-1}>{openedPost.title}</h2>
          {!readOnly && (
            <ActionsMenu label="게시글 메뉴" busy={busy}
              onEdit={openedPost.can_edit ? () => {
                setWriteError('')
                setDeleteError('')
                setDraft({ title: openedPost.title, text: openedPost.text })
              } : undefined}
              onDelete={openedPost.can_delete ? deletePost : undefined} />
          )}
        </div>
        {deleteError && <p className="warn" role="alert">{deleteError}</p>}
        <div className="community-post-detail">
          <div className="community-post-meta sub">
            <span className="community-category">{sectionLabel(openedPost.section)}</span>
            <span className="community-author">{openedPost.author_name || '작성자 미상'}</span>
            {openedPost.label === '예시 글' ? <span>예시 글</span> : (
              <PostTime at={openedPost.at} editedAt={openedPost.edited_at} />
            )}
          </div>
          <p>{openedPost.text}</p>
          {openedPost.id && <BangComments path={`${base}/${openedPost.id}/comments`}
            count={openedPost.comment_count} maxText={meta?.max_text}
            onCountChange={count => setPosts(current => current.map(post =>
              post.id === openedPost.id ? { ...post, comment_count: count } : post))} />}
        </div>
      </section>
    )
  }

  if (draft) {
    return (
      <section className="card community-board" aria-labelledby="community-title">
        <div className="community-screen-heading">
          <BackButton onClick={() => setDraft(null)} disabled={busy}
            label={openedPost ? '글 상세로 돌아가기' : undefined} />
          <h2 id="community-title" ref={heading} tabIndex={-1}>{openedPost ? '글 수정' : '글쓰기'}</h2>
        </div>
        <form className="community-compose" onSubmit={submit}>
          {!openedPost && (
            <label>분류
              <select className="created-select" value={draft.section} disabled={busy}
                onChange={event => setDraft({ ...draft, section: event.target.value })}>
                {sections.map(name => <option key={name} value={name}>{sectionLabel(name)}</option>)}
              </select>
            </label>
          )}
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
            <button type="submit" className="solid-button" disabled={busy || !draft.title.trim() || !draft.text.trim()}>
              {openedPost ? (busy ? '저장 중…' : '저장') : (busy ? '등록 중…' : '등록')}
            </button>
          </div>
        </form>
      </section>
    )
  }

  return (
    <section className="card community-board" aria-labelledby="community-title">
      <div className="community-heading">
        <div>
          <h2 id="community-title" ref={heading} tabIndex={-1}>{COMMUNITY_TAB}</h2>
          <p className="sub">{caseTitle} · {readOnly ? '읽기 전용' : '사건 커뮤니티'}</p>
        </div>
        {meta && <button type="button" className="solid-button" onClick={() => {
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

        {loadError ? <p className="warn" role="alert">{loadError}</p>
          : posts === null ? <CarLoader label="사고해결방 게시글을 불러오는 중" />
          : visiblePosts.length === 0 ? <p className="community-empty sub">게시글이 없습니다.</p>
          : <ul className="community-posts" aria-label="게시글 목록">
            {visiblePosts.map((post, index) => (
              <li key={post.id ?? `example-${post.section}-${index}`}>
                <button type="button" className="community-post-title" onClick={() => {
                  setDeleteError('')
                  setOpenedPost(post)
                }}>
                  {post.title}
                </button>
                <span className="sub community-list-meta">
                  <span>{post.author_name || '작성자 미상'}</span>
                  <PostTime at={post.at} editedAt={post.edited_at} dateOnly />
                  <span>댓글 {post.comment_count}개</span>
                </span>
              </li>
            ))}
          </ul>}
      </div>
    </section>
  )
}
