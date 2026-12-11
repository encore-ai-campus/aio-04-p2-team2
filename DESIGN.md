---
name: DMA
description: 교통사고 자료를 사건별로 모으고 확인할 곳을 알려 주는 자료 정리 도구
colors:
  ink: "#111827"
  ink-2: "#374151"
  sub: "#4B5563"
  muted: "#6B7280"
  bg: "#F5F6F8"
  surface: "#FFFFFF"
  sunken: "#F3F5F8"
  hover: "#EEF0F3"
  segment: "#EBEDF0"
  line: "#E2E5EA"
  border-input: "#9CA3AF"
  navy: "#1E4A7A"
  navy-deep: "#183E68"
  navy-tint: "#E8EEF5"
  amber: "#7A4206"
  amber-tint: "#FFF8EA"
  danger: "#B42318"
  danger-tint: "#FDECEC"
  success: "#166534"
  success-tint: "#EFF8F1"
  focus: "#D38A2C"
typography:
  display:
    fontFamily: "Pretendard Variable, Pretendard, Noto Sans KR, system-ui, sans-serif"
    fontSize: "clamp(32px, 4.4vw, 48px)"
    fontWeight: 700
    lineHeight: 1.25
    letterSpacing: "-0.02em"
  headline:
    fontFamily: "Pretendard Variable, Pretendard, Noto Sans KR, system-ui, sans-serif"
    fontSize: "28px"
    fontWeight: 700
    lineHeight: 1.35
    letterSpacing: "-0.01em"
  title:
    fontFamily: "Pretendard Variable, Pretendard, Noto Sans KR, system-ui, sans-serif"
    fontSize: "20px"
    fontWeight: 700
    lineHeight: 1.4
  body:
    fontFamily: "Pretendard Variable, Pretendard, Noto Sans KR, system-ui, sans-serif"
    fontSize: "16px"
    fontWeight: 400
    lineHeight: 1.5
  label:
    fontFamily: "Pretendard Variable, Pretendard, Noto Sans KR, system-ui, sans-serif"
    fontSize: "14px"
    fontWeight: 600
    lineHeight: 1.3
  caption:
    fontFamily: "Pretendard Variable, Pretendard, Noto Sans KR, system-ui, sans-serif"
    fontSize: "13px"
    fontWeight: 400
    lineHeight: 1.5
rounded:
  sm: "6px"
  md: "8px"
  lg: "12px"
  xl: "16px"
spacing:
  "1": "4px"
  "2": "8px"
  "3": "12px"
  "4": "16px"
  "5": "20px"
  "6": "24px"
  "8": "32px"
  "10": "40px"
  "12": "48px"
components:
  button-primary:
    backgroundColor: "{colors.navy}"
    textColor: "{colors.surface}"
    typography: "{typography.label}"
    rounded: "{rounded.md}"
    padding: "0 16px"
    height: "40px"
  button-primary-hover:
    backgroundColor: "{colors.navy-deep}"
  button-secondary:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    typography: "{typography.label}"
    rounded: "{rounded.md}"
    padding: "0 16px"
    height: "40px"
  button-quiet:
    backgroundColor: "transparent"
    textColor: "{colors.sub}"
    rounded: "{rounded.md}"
    height: "40px"
  button-danger:
    backgroundColor: "transparent"
    textColor: "{colors.danger}"
    rounded: "{rounded.md}"
    height: "40px"
  segmented:
    backgroundColor: "{colors.segment}"
    rounded: "{rounded.lg}"
    padding: "4px"
  segmented-selected:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.sm}"
    height: "32px"
  card:
    backgroundColor: "{colors.surface}"
    rounded: "{rounded.lg}"
    padding: "20px"
  badge-confirmed:
    backgroundColor: "{colors.navy-tint}"
    textColor: "{colors.navy}"
    rounded: "{rounded.sm}"
    padding: "2px 8px"
  badge-needs-check:
    backgroundColor: "{colors.amber-tint}"
    textColor: "{colors.amber}"
    rounded: "{rounded.sm}"
    padding: "2px 8px"
  file-row:
    backgroundColor: "{colors.surface}"
    height: "52px"
    padding: "6px 6px 6px 12px"
---

# Design System: DMA

## Overview

**Creative North Star: "차분한 사고 서류철"**

DMA는 사고를 겪은 사람이 흩어진 자료를 한 장씩 철해 두는 서류철처럼 보여야 합니다. 화면의 바탕과 테두리는 조용한 회색으로 물러나 있고, 색은 "확인됐는가, 아직 확인이 필요한가"를 말할 때만 씁니다. 사용자는 불안한 상태로 들어오기 때문에, 화면은 무엇이 끝났고 무엇이 남았는지를 차분하고 정확하게 보여 주는 데 집중합니다.

입체감은 거의 없습니다. 카드는 옅은 선 하나로 구분하고, 그림자는 화면 위에 떠 있는 것(확인 창, 펼친 메뉴, 로딩바)에만 씁니다. 그라데이션, 반짝이, 보라색, 빛나는 효과처럼 AI 서비스를 떠올리게 하는 화려함은 쓰지 않습니다.

**Key Characteristics:**
- 중립 회색 바탕 위에 네이비 강조색 하나
- 확인은 네이비 실선, 확인 필요는 앰버 점선: 색과 모양을 함께 써서 색약 사용자도 구분
- 이동은 왼쪽 위, 동작은 오른쪽, 주 버튼은 묶음의 맨 오른쪽
- 한 영역에 주 버튼 하나

## Colors

거의 무채색인 바탕에, 의미가 있을 때만 쓰는 네이비와 앰버.

### Primary
- **서류철 네이비** (#1E4A7A): 주 버튼, 선택된 탭 밑줄, 확인 표시(실선 점·배지), 링크. 한 화면에서 넓은 면에 쓰는 곳은 첫 화면의 "새 사건 만들기" 카드뿐입니다.
- **확인 도장 바탕** (#E8EEF5): 선택된 항목, 확인됨 배지, 선택 카드의 바탕.

### Secondary
- **확인 필요 앰버** (#7A4206 / 바탕 #FFF8EA): 아직 확인이 필요한 자료, 불일치 수치. 항상 점선과 함께 씁니다.

### Neutral
- **잉크** (#111827): 본문과 제목.
- **보조 글자** (#4B5563): 설명, 라벨, 메타 정보.
- **흐린 글자** (#6B7280): "입력 전" 같은 빈 값, 파일 크기.
- **바탕** (#F5F6F8), **표면** (#FFFFFF), **움푹한 면** (#F3F5F8): 화면 → 카드 → 카드 안 보조 영역.
- **옅은 선** (ink 8% `#11182714`, 15% `#11182726`): 카드·목록 구분선과 보조 버튼 테두리.

### Named Rules
**The 두 가지 상태 Rule.** 화면의 모든 상태는 "확인됨(네이비 실선)"과 "확인 필요(앰버 점선)" 중 하나로 보이게 합니다. 자료가 없으면 회색 점선을 씁니다. 빨강은 불일치와 삭제에만 씁니다.

## Typography

**Body Font:** Pretendard Variable (fallback: Noto Sans KR, system-ui). 한글 획이 고르고 숫자 폭이 일정해 금액·날짜 대조에 맞습니다.

### Hierarchy
- **Display** (700, clamp 32–48px, 1.25, -0.02em): 첫 화면·로그인의 큰 제목에만.
- **Headline** (700, 28px, 1.35): 사건 목록·새 사건 같은 화면 제목.
- **Title** (700, 20px, 1.4): 카드 제목, 사건명.
- **Body** (400, 16px, 1.5): 본문.
- **Label** (600, 14px): 버튼, 폼 라벨, 목록 제목.
- **Caption** (400, 13px / 12px): 설명, 출처, 파일 정보.

크기는 10·12·13·14·16·18·20·24·28px(`--fs-*`)만 씁니다. 숫자에는 `font-variant-numeric: tabular-nums`, 줄바꿈은 `word-break: keep-all`.

### Named Rules
**The 라벨 없는 제목 Rule.** 제목 위에 작은 굵은 라벨(kicker)을 달지 않습니다. 제목이 할 말을 직접 합니다.

## Layout

- 콘텐츠 폭 최대 1180px, 좌우 여백 24px. 상단 바, 경로 표시, 사건 머리, 탭, 본문의 왼쪽 시작선이 모두 같습니다.
- 간격은 4px 격자(`--sp-1`~`--sp-12`: 4, 8, 12, 16, 20, 24, 32, 40, 48px). 그룹 안은 좁게(8–12), 그룹 사이는 넓게(24–32).
- 중단점: 860px(로그인 2단 → 1단), 640px(카드 그리드 1단, 하단 띠 고정 해제), 480·420px(탭과 상단 바 압축).

## Elevation & Depth

거의 평평합니다. 깊이는 바탕(#F5F6F8) → 카드(흰색 + 옅은 선)의 면 차이로 만듭니다.

**Shadow Vocabulary**
- 떠 있는 창 (`0 16px 48px #1118272E`): 확인 창, 공유 창.
- 작은 들림 (`0 1px 2px #1118270A, 0 8px 24px #1118270A`): 로그인 카드, 로딩바.
- 세그먼트 선택 칸 (`0 1px 2px #11182714`).

### Named Rules
**The 떠 있는 것만 그림자 Rule.** 화면 위에 겹쳐 뜨는 요소에만 그림자를 씁니다. 카드에 마우스를 올려도 들리지 않습니다.

## Shapes

모서리는 4단계: 6px(배지, 세그먼트 안 칸), 8px(버튼, 입력칸), 12px(카드, 목록 묶음, 파일 목록), 16px(로그인 카드, 첫 화면 카드, 확인 창). 안쪽 모서리는 바깥 모서리에서 안쪽 여백을 뺀 값입니다. 알약 모양은 상태 점과 사고 경위 맵의 가운데 원에만 씁니다.

## Components

### Buttons
역할 4종(`.solid-button`, `.cmbtn`/`.btn-secondary`, `.btn-quiet`, `.btn-danger`), 크기 3단계: 기본 40px(14px·600), 작게 `.btn-sm` 32px(13px, 상단 바·표 안·행 동작), 크게 48px(16px, 로그인·닉네임·새 사건처럼 꽉 찬 폼만). 터치 화면에서는 모두 최소 44px.

**The 같은 줄 같은 크기 Rule.** 한 줄에 나란히 놓인 버튼은 색만 다르고 높이·글자 크기·굵기는 같습니다.
- **주 버튼:** 네이비 바탕, 흰 글자. 마우스를 올리면 #183E68, 누르면 99%로 살짝 줄어듭니다. 영역마다 하나.
- **보조 버튼:** 흰 바탕, 15% 선, 잉크 글자. 마우스를 올리면 바탕 #F5F6F8.
- **조용한 버튼:** 테두리 없음, 보조 글자. 취소·닫기·이전으로·로그아웃.
- **위험 버튼:** 조용한 버튼 모양에 빨간 글자. 확인 창 안에서는 빨간 바탕(`.btn-danger.solid`).
- **아이콘 버튼** (`.icon-btn`, 40px, 터치 44px): `aria-label` 필수. 휴지통에 마우스를 올리면 빨강.
- 포커스: 3px #D38A2C 외곽선, 2px 띄움.

### Segmented control
탭 안의 하위 전환과 보기 전환(`.segmented`, `.analysis-tabs`). 회색(#EBEDF0) 틀 안에서 선택된 칸만 흰색.

### Navigation
- **경로 표시**(`Breadcrumb`): 모든 안쪽 화면 맨 위 `첫 화면 › 사건 목록 › 사건명`.
- **패널 안 이동:** 조용한 버튼 "‹ 목록".
- **위쪽 탭:** 2px 네이비 밑줄.

### Lists
- **누르는 목록**(`.list-card` > `.list-row`): 한 카드 안의 줄, 제목 16px + 회색 13px + 꺾쇠 아이콘.
- **정보 목록:** 라벨 13px 보조 글자, 값 보통 굵기, 빈 값은 `.empty-value` "입력 전".

### File row (Signature)
`FileRow`: 종류 아이콘(36px) · 파일명(밑줄 없음, 말줄임) · 형식·크기 · 오른쪽 끝 내려받기·휴지통. 올리기 전 첨부는 X로 빼고, 올리는 중에는 줄 안에 4px 네이비 진행 막대. 올리는 곳은 점선 상자 하나에 "파일을 끌어다 놓거나 **파일 선택**".

### Confirm dialog
`confirmDialog({ title, body, action, danger })`: 브라우저 기본 경고창을 대신합니다. 제목은 할 일을 묻고, 버튼은 오른쪽 아래 [취소][동작 이름].

### Badges
6px 모서리, 12px 600. 확인됨(네이비 연한 바탕 + 실선), 확인 필요(앰버 바탕 + 점선), 자료 없음(회색 + 점선), 불일치(빨강 연한 바탕 + 실선).

## Do's and Don'ts

### Do:
- **Do** 색·크기·간격·모서리는 `style.css`의 `:root` 토큰(`--navy`, `--fs-md`, `--sp-4`, `--r-lg` 등)으로 씁니다.
- **Do** 새 버튼·파일·확인 창은 `components/ui.jsx`와 공용 클래스를 씁니다.
- **Do** 저장·확인 같은 주 동작은 오른쪽 아래, 카드 단위 동작은 카드 제목 줄 오른쪽에 둡니다.
- **Do** 확인 창 제목에 "무엇을 할지"를, 본문에 "무엇이 같이 바뀌는지"를 씁니다.

### Don't:
- **Don't** 그라데이션, 반짝이, 보라색, 빛나는 그림자처럼 AI 서비스 같은 장식을 쓰지 않습니다.
- **Don't** 제목 위에 작은 라벨(kicker)을 달지 않습니다.
- **Don't** "×", "→", "▸", "⋮", 이모지 같은 문자를 아이콘으로 쓰지 않습니다. `components/ui.jsx`의 선 아이콘을 씁니다.
- **Don't** `window.confirm`·`window.alert`를 쓰지 않습니다.
- **Don't** 같은 상태를 다른 말로 부르지 않습니다. 화면 문구는 "확인됨 / 확인 필요 / 자료 없음 / 불일치 / 입력 전"을 씁니다.
- **Don't** 카드에 마우스를 올렸을 때 들어 올리거나(translateY) 그림자를 키우지 않습니다.
