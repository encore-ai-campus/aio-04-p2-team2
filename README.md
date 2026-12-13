# DMA 사고 자료 대시보드


기술: React(화면) / FastAPI(서버, 계산) / Supabase PostgreSQL(신규 사건·원본 파일 저장, 접속 URL로 직접 연결) / 선택적 외부 LLM API.
Supabase Auth에서 보낸 이메일의 확인 버튼으로 가입·로그인합니다. 첫 로그인에서 닉네임을 확정합니다. 구글은 상단의 [간편인증 관리]에서 연결하는 추가 로그인 수단입니다. 서비스의 기본 이메일은 Supabase Auth에서 인증한 이메일이며, 제공자 이메일은 앱 DB에 별도로 저장하지 않습니다. 앱 DB의 이메일 사본과 Supabase 토큰은 AES-GCM으로 암호화합니다. Supabase Auth 자체의 `auth.users.email`은 Supabase가 관리하므로 앱의 `AUTH_EMAIL_KEY`로 암호화되지 않습니다.

## Supabase Auth 설정

아래 메뉴는 [Supabase Dashboard](https://supabase.com/dashboard)에서 **사용할 프로젝트를 연 다음**의 경로입니다. 메뉴 이름이 바뀌면 연결된 공식 문서의 최신 화면을 확인하세요. 팀에서 같은 프로젝트를 쓰면 Auth 설정과 SQL 실행은 프로젝트에 한 번 적용하고, 각 PC의 `.env`만 따로 설정합니다.

### 1. 프로젝트 주소·키와 로컬 `.env`

| 설정할 값 | Supabase 메뉴와 확인 방법 | 프로젝트 루트 `.env` 변수 |
| --- | --- | --- |
| Auth 프로젝트 URL (`https://<project-ref>.supabase.co`) | **프로젝트 화면** 상단 **Connect**를 눌러 열린 창의 **Project URL**을 복사. 보이지 않으면 **Project Settings → API Keys**의 Project URL 확인 | `SUPABASE_AUTH_URL` |
| Publishable key 또는 이전 형식의 anon key | **Project Settings → API Keys**에서 복사 | `SUPABASE_ANON_KEY` |
| PostgreSQL 접속 URI | 상단 **Connect → Session pooler → URI**에서 복사하고 `[YOUR-PASSWORD]`를 DB 비밀번호로 교체 | `SUPABASE_URL` |

`SUPABASE_AUTH_URL`은 HTTPS 주소이고, `SUPABASE_URL`은 `postgresql://`로 시작하는 DB 접속 주소입니다. 둘을 바꾸어 입력하면 로그인 또는 DB 연결이 실패합니다. `SUPABASE_ANON_KEY`에는 **secret/service_role 키를 넣지 않습니다**. DB 접속 URI에는 비밀번호가 포함되므로 `.env`는 Git에 올리지 않습니다. 기존 DB의 URI 설정은 아래 [Git에서 받은 뒤 로컬 실행](#git에서-받은-뒤-로컬-실행)도 참고하세요. ([Supabase API 키 안내](https://supabase.com/docs/guides/api/api-keys))

Supabase 이메일 인증에는 `SUPABASE_AUTH_URL`과 `SUPABASE_ANON_KEY`가 필요합니다. 사건은 공유 Supabase DB에만 저장하므로 `SUPABASE_URL`이 꼭 필요합니다. 비어 있거나 서버를 켤 때 Supabase에 연결되지 않으면 서버가 시작되지 않습니다(`.env`에 `DMA_LOCAL_DB=1`을 넣으면 주소와 관계없이 로컬 SQLite로 실행되고, 없거나 비었거나 `0`이면 Supabase로 실행). `AUTH_BASE_URL`은 생략 시 `http://localhost:8000`이 기본값이지만, 다른 포트나 배포 주소에서는 명시해야 합니다. 실제 이메일 인증에는 아래의 `AUTH_EMAIL_KEY`도 설정해야 합니다.

### 2. 이메일 가입과 계정 연결 허용

1. **Authentication → Sign In / Providers → User Signups**에서 **Allow new users to sign up**을 켭니다.
2. 같은 화면의 **Identity Linking**에서 **Allow manual linking**을 켭니다. 로그인한 사용자가 구글 계정을 추가 연결할 때 필요합니다.
3. **Authentication → Sign In / Providers → Email**을 열어 이메일 제공자를 켜고 **Confirm email**을 켭니다. 신규 가입자가 메일 확인 버튼을 눌러야 로그인됩니다. 변경한 항목마다 **Save**를 누릅니다. ([Auth 일반 설정](https://supabase.com/docs/guides/auth/general-configuration), [Identity Linking](https://supabase.com/docs/guides/auth/auth-identity-linking))

### 3. 앱 주소와 리다이렉트

**Authentication → URL Configuration**에서 로컬 개발 기준으로 다음을 설정합니다.

| 항목 | 입력값 | 용도 |
| --- | --- | --- |
| **Site URL** | `http://localhost:8000` | 이메일 템플릿의 `{{ .SiteURL }}`에 들어갈 주소 |
| **Redirect URLs** | `http://localhost:8000/**` 추가 | 간편로그인 완료와 계정 연결 콜백 허용 |
| 루트 `.env`의 `AUTH_BASE_URL` | `http://localhost:8000` | 앱이 만드는 간편로그인 리다이렉트 주소 |

세 주소의 호스트와 포트를 맞추고 끝의 `/`는 넣지 않습니다. `localhost`로 설정했다면 메일 확인 링크도 **앱 서버가 실행 중인 PC에서** 열어야 합니다. `run.bat -Port 8001`을 쓴다면 위 값들도 `8001`로 바꿉니다. 외부에서 쓰는 서버는 공개 HTTPS 주소를 Site URL과 `AUTH_BASE_URL`에 쓰고, Redirect URLs에도 해당 주소를 추가합니다. 이메일 확인 버튼은 `/api/auth/email/confirm`으로 이동하며, 간편로그인은 앱의 `/` 또는 `/api/auth/link/callback`으로 돌아옵니다. ([Redirect URL 설정](https://supabase.com/docs/guides/auth/redirect-urls))

### 4. 인증 메일 제목과 본문

**Authentication → Email Templates**에서 아래 두 템플릿을 **각각 열어** 제목을 입력하고, 해당 HTML 파일의 **전체 내용을 복사해 본문 편집기에 붙여넣은 뒤 Save**합니다. 파일 경로 자체를 본문에 입력하는 방식이 아닙니다.

| Supabase 템플릿 | 제목 | 복사할 파일 | 보내는 때 |
| --- | --- | --- | --- |
| **Confirm sign up** | `DMA 가입을 완료해 주세요` | `supabase/email/email_confirmation_template.html` | 신규 이메일 가입 확인 |
| **Magic link or OTP** | `DMA 요청을 확인해 주세요` | `supabase/email/email_account_verification_template.html` | 기존 계정의 이메일 재로그인, 간편로그인 연결 해제 확인 |

두 파일의 `{{ .SiteURL }}`과 `{{ .TokenHash }}`는 Supabase가 메일 발송 시 채우므로 그대로 둡니다. 이 앱은 메일의 버튼을 사용하는 방식이므로 기존 `{{ .Token }}` 인증번호나 `{{ .ConfirmationURL }}` 링크로 바꾸지 않습니다. **일반적인 간편로그인에는 인증 메일이 매번 발송되지 않습니다.** ([이메일 템플릿](https://supabase.com/docs/guides/auth/auth-email-templates), [비밀번호 없는 이메일 로그인](https://supabase.com/docs/guides/auth/auth-email-passwordless))

팀 계정 외의 실제 주소로 메일을 보내려면 **Authentication → Emails → SMTP Settings**에서 Custom SMTP의 발신 주소·서버·포트·계정·비밀번호를 설정합니다. SMTP 제공 업체에서 받은 값이 필요합니다. 기본 메일 발송에는 수신 대상과 발송량 제한이 있어 팀 외 사용자 테스트에 맞지 않습니다. ([Custom SMTP](https://supabase.com/docs/guides/auth/auth-smtp))

### 5. 간편로그인 제공자

먼저 **Authentication → Sign In / Providers → Auth Providers**에서 사용할 제공자를 켭니다. 각 제공자의 개발자 콘솔에서 별도 OAuth 앱과 Client ID/Secret을 만들고 Supabase 설정 화면에 입력해야 합니다. **제공자 개발자 콘솔의 콜백 주소에는 Supabase가 표시하는 Callback URL**을 등록합니다. `http://localhost:8000/api/auth/link/callback`은 제공자 콘솔에 넣는 주소가 아니라 Supabase 인증 이후 앱으로 돌아오는 주소입니다.

| 제공자 | Supabase에서 열 메뉴 | 준비할 값과 주의사항 |
| --- | --- | --- |
| 구글 | **Auth Providers → Google** | Google Cloud Console의 OAuth Client ID·Secret; Supabase가 표시하는 Callback URL을 Google의 승인된 리다이렉트 URI에 등록 ([설정 문서](https://supabase.com/docs/guides/auth/social-sign-in/auth-google)) |

설정을 마치고 실제 로그인을 확인한 제공자만 `.env`의 `SUPABASE_AUTH_PROVIDERS=google`처럼 쉼표로 적습니다. [간편인증 관리]에서 구글 계정을 연결·해제할 수 있으며, 사용자의 기본 이메일은 Supabase Auth에서 확인한 이메일입니다. **Authentication → OAuth Server**는 이 앱 설정에 필요하지 않습니다. 그것은 Supabase를 다른 앱의 OAuth 제공자로 사용할 때의 기능입니다.

로그인·계정 연결 화면은 Supabase Auth의 실제 제공자 활성화 상태도 확인합니다. `.env`에 제공자 이름만 적고 Supabase의 제공자를 켜지 않았다면 버튼에 **Supabase에서 활성화 필요**가 표시됩니다. 서버는 이 상태를 1분 동안 저장해 두므로, Supabase 설정을 저장하고 1분쯤 뒤 앱 화면을 새로고침하면 버튼이 바뀝니다. 서버를 다시 켜면 바로 반영됩니다.

### 6. 암호화 키와 DB 스키마

프로젝트 루트에서 아래 명령의 출력값을 `.env`의 `AUTH_EMAIL_KEY`에 넣습니다.

```powershell
.venv\Scripts\python.exe -c "import base64,secrets; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())"
```

같은 DB를 쓰는 모든 서버에는 **동일한 키**를 설정합니다. 키를 잃으면 앱 DB의 이메일 사본과 저장된 세션 토큰을 복호화할 수 없습니다. 이 키는 Supabase의 `auth.users.email`을 암호화하는 설정은 아닙니다.

**SQL Editor → New query**에서 `supabase/accident_schema.sql`의 전체 내용을 붙여넣고 **Run**을 누릅니다. 이후 **Database → Tables**에서 `accident` 스키마의 사건·프로필·세션·간편로그인 연결 테이블을 확인합니다. 공유 DB에서는 팀원 한 사람이 실행하면 됩니다. 이미 있는 테이블은 건드리지 않습니다. 로컬 SQLite는 테이블을 자동 생성합니다. Auth 메뉴 설정이나 `.env` 작성만으로 이 SQL이 자동 실행되지는 않습니다.

### 7. 로컬에서 확인

`run.bat`을 실행해 `http://localhost:8000`에서 이메일 가입 → 메일의 **확인하고 로그인** → 닉네임 확정 순서로 확인합니다. 기존 계정은 이메일 재로그인 시 **Magic link or OTP** 템플릿의 메일을 받습니다. 간편로그인은 제공자를 실제 연결한 뒤 확인합니다. `.env`의 `SUPABASE_AUTH_URL`, `SUPABASE_ANON_KEY`, `AUTH_EMAIL_KEY` 또는 SQL이 빠졌으면 기능이 완료되지 않습니다.

메일의 확인 버튼을 누르면 확인 페이지가 토큰을 주소의 `#` 뒤(서버로 보내지 않는 부분)에 실어 앱으로 넘기고, 앱이 그 토큰으로 로그인 세션을 만듭니다. 링크 미리보기나 보안 검사 프로그램이 링크를 열어도 토큰은 쓰이지 않습니다. 인증 확인부터 사건 목록까지는 차 모양 로딩바 하나만 보입니다. 이메일 인증 후 Supabase 사용자 ID를 사건 소유자 ID로 사용합니다. 최초 로그인 시 닉네임(한글·영문·숫자·`_` 및 글자 사이 공백, 2~20자)을 중복 확인하고 변경 불가에 동의한 뒤 확정합니다. 앞뒤 공백은 허용하지 않습니다. 간편로그인은 [간편인증 관리]에서 제공자별로 연결하며, 연결한 제공자만 앱 로그인에 쓸 수 있습니다. 해제 전에는 기본 이메일로 받은 확인 버튼을 다시 눌러 인증합니다. 모든 간편로그인을 해제해도 이메일 인증으로 로그인할 수 있습니다.

개발과 시험도 같은 이메일 로그인으로 합니다. 비밀번호 없는 개발용 계정은 없습니다.

## 로그인과 사건 소유자

사건 API(`/api/cases`)는 이메일 로그인과 닉네임 확정을 마친 뒤에만 쓸 수 있고, 로그인 전에는 401을 돌려줍니다. 로그인 세션은 `dma_session` 쿠키에 저장됩니다. 새 사건에는 로그인한 Supabase 사용자 ID가 `owner_id`로 저장되고, 사건 목록에는 그 계정의 사건만 보입니다. 다른 계정의 사건 API는 403을 돌려줍니다. 공유 링크(`/api/shared/{token}`)는 로그인 없이 열립니다.

- 현재 사용자와 사건 접근 검사: `backend/app/api/session.py`
- 로그인 화면과 상단 표시줄: `frontend/src/features/session/LoginScreen.jsx`, `SessionBar.jsx`
- 테스트와 채점 도구(`scripts/eval_analysis.py`)는 임시 DB에 시험용 로그인 세션을 만들어 씁니다: `backend/tests/login_helper.py`
- 시연용 가상 사건은 로그인해 닉네임을 정한 계정에 만듭니다: `backend/scripts/seed_fake_demo.py 닉네임 [팀샘플_닉네임]`

### 세션 정책

- 로그인은 최대 30일 유지되고, 7일 동안 쓰지 않으면 만료됩니다. 마지막 사용 시각은 10분에 한 번만 기록합니다.
- 요청마다 Supabase Auth를 부르지 않습니다. 저장해 둔 access 토큰이 2분 안에 만료될 때만 refresh 토큰으로 갱신하고, 같은 세션의 갱신은 한 번만 일어납니다.
- refresh 토큰이 거절되면(400·401 등) 세션을 지워 로그아웃합니다. 네트워크 오류·429·5xx처럼 일시적인 문제면 세션을 그대로 두고 그 요청만 503으로 답합니다.
- 계정 확인·간편로그인 연결·해제·닉네임 확정처럼 계정을 바꾸는 요청은 항상 Supabase Auth에 다시 확인합니다.
- 로그아웃은 Supabase를 확인하지 않고 지금 기기의 세션만 지웁니다. 만료된 세션은 로그인할 때와 하루 한 번 정리합니다.
- 속도를 위해 세션은 60초, 사건 기본 정보(제목·사고일·소유자)는 60초 동안 서버 메모리에 둡니다. 사건 정보를 저장하거나 닉네임을 정하면 바로 지웁니다.
- 로그인 화면의 간편로그인 상태(Supabase 제공자 켜짐 여부)는 서버가 켜질 때 미리 받아 1분 동안 저장합니다. 1분이 지나면 이전 상태를 바로 보여 주고 뒤에서 새로 받습니다.
- 설정값: `backend/app/db/auth_store.py`의 `SESSION_DAYS`, `IDLE_DAYS` 등

첫 화면에서 새 사건을 만들거나 기존 사건 목록을 열 수 있습니다. 사건 화면에는 대시보드·사건 정보·자료 추천·분석 결과 탭이 있습니다. 타임밴드·계산표·사고 경위 맵은 [분석 결과]에서 전환하며, 하단 타임라인은 유지됩니다. 사건 제목 오른쪽의 [사건 공유]에서 공유 대상 이름을 붙여 링크를 여러 개 만들고 각 링크의 공유를 켜거나 끌 수 있습니다. 공유를 끄면 해당 링크의 접근이 중단되고, 다시 켜면 같은 주소로 접근할 수 있습니다. [공유자 소통공간]에서 각 링크로 작성한 글과 댓글의 작성자는 해당 이름으로 표시됩니다. 공유자는 DMA 사용자의 글과 같은 링크의 글을 보며, DMA 사용자가 별도로 전체 공개한 다른 공유자의 글도 볼 수 있습니다. DMA 사용자는 전체 글을 보고 링크별로 필터링할 수 있습니다. 공유자는 자신의 글을 수정하거나 목록에서 숨길 수 있습니다. `.env`의 `SUPABASE_URL`에 PostgreSQL 접속 URL이 있으면 사건과 게시판 데이터를 Supabase PostgreSQL의 `accident` 스키마에 저장합니다. 연결값이 없으면 기존 로컬 SQLite와 `backend/.uploads/`를 사용합니다.

## 신규 사건 시험

1. 사고일 `2026-11-17`, 사건명 `교차로 접촉 샘플`로 새 사건을 만듭니다. 사건 번호는 사건을 만든 날짜(한국 시간)와 그날의 순번으로 `20261213-00001` 형식으로 붙고, 다음 날은 `00001`부터 다시 셉니다. 사고일을 고쳐도 바뀌지 않습니다.
2. 대시보드에서 [사건 정보·유형 선택]을 열고 [수정]을 누릅니다. 사고경위서 파일을 선택하거나 본문을 붙여넣고 [AI로 사건 정보 채우기]를 누르세요. 사고경위서, 보험사 사고접수 내역, 교통사고사실확인원을 한 번에 선택할 수 있습니다. PDF·PNG·JPG·UTF-8 TXT의 내용을 OpenAI로 보내 서류를 분류하고 사고 경위·장소·시각처럼 확인 가능한 항목을 채웁니다. 기존 입력과 서류마다 다른 값은 자동으로 덮어쓰지 않습니다. 확인 후 [사고 내용 저장]을 누르면 저장한 사건 정보가 표시됩니다.
3. 판단에 필요한 추가 정보가 있으면 알고 있는 사실을 먼저 선택합니다. 같은 [사고유형 선택] 영역에서 AI 추천을 받거나 도표를 직접 고를 수 있습니다. 해당 도표가 없으면 [해당 도표 없음 · 담당자 검토]를 선택합니다.
4. 유형 선택 후 자동으로 [자료 추천]으로 이동합니다. 추천 자료 옆에서 업로드하거나, [추가 자료]에서 제목을 정해 파일을 올립니다. 유형 변경 시 새 추천 목록에서 빠지는 기존 파일이 있으면 파일명과 함께 확인창이 표시됩니다. 파일은 삭제되지 않고 제외 자료로 보관됩니다.
5. 추정 손해액을 확인하려면 추천 자료의 E16 수리견적서에 원본(`backend/tests/fixtures/견적서_예시.txt` 사용 가능)을 올리고, 아래 [견적서 확인]에서 항목·금액을 원본과 대조해 저장합니다. UTF-8 TXT와 텍스트 PDF는 초안을 추출합니다. 스캔 PDF·이미지는 수동 확인 입력이 필요합니다. 확인 전 초안은 계산표에 반영하지 않습니다.
6. [분석 결과]의 근인맵은 사고 경위 문장의 사건 단계를 나눈 초안입니다. 업로드 자료는 관련 노드에 ‘내용 대조 전’으로 연결되며, [내용 확인]은 사용자의 확인 상태로 저장됩니다. 사고 경위나 연결 자료가 바뀌면 해당 노드의 확인 상태는 다시 미확정이 됩니다.
7. [사건 정보]에서 파일과 해시를, 대시보드와 [분석 결과]에서 입력값에 따른 대조·타임밴드·계산표·근인맵을 확인합니다. 새로고침 후에도 저장값이 남습니다.

TXT·PDF·PNG·JPG 파일은 10MB, MP4·MOV 영상은 100MB까지 올릴 수 있습니다. 유형 선택 전에는 업로드할 수 없습니다. 파일은 원본 바이트의 SHA-256과 함께 저장하고 다운로드할 수 있습니다. [자료 추천]에는 선택된 유형의 자료만 표시하고, 같은 종류의 자료는 한 번만 표시됩니다. 추천 자료 옆에서 업로드·교체·삭제·다운로드할 수 있으며, 추가 자료는 제목 수정도 가능합니다. 교체 시 파일 ID와 자료 종류는 유지하고 파일명·내용·해시는 갱신됩니다. 사고 경위나 장소를 바꾸면 수동 확인 사실이 초기화됩니다.

사고유형 추천 버튼은 `LLM_API_KEY`가 설정되어 있으면 AI가 구조화된 도표 후보 중에서 제안합니다. 키가 없거나 호출에 실패하면 화면에 **규칙 기반**이라고 표시하고, 입력 문장 단서와 도표 적용 조건에서 후보와 추가 질문을 만듭니다. 어느 경우에도 사용자가 유형을 선택해야 자료 추천과 업로드가 시작됩니다.

도표 후보는 손해보험협회 공식 도표 중 수동으로 색인한 일부(현재 7건)를 대상으로 합니다. 문장에서 언급되지 않은 신호·차로·차량 상태는 미상이며, 후보가 나오더라도 적용 조건과 공식 원문을 확인해야 합니다. 추천 자료는 선택된 유형의 사실을 확인하기 위한 서비스 제안이며 공식 필수 제출 목록이 아닙니다. 공식 PDF·도표 원문은 저장하지 않고 도표 링크만 제공합니다. 이미지·스캔 PDF의 OCR은 아직 없고, 신규 사건의 추정 비율은 제시하지 않습니다.

사건 제목 오른쪽의 [사건 공유]에서 읽기 전용 링크를 만들면 공유 화면에서 사건의 탭을 열람하고 자료를 다운로드할 수 있습니다. 사건 소유자는 같은 창에서 각 링크의 공유 상태를 바꿀 수 있습니다. 이 링크는 실제 개인정보 공유에 사용하지 마세요.

## Git에서 받은 뒤 로컬 실행

1. Windows에 [Node.js](https://nodejs.org/)와 [uv](https://docs.astral.sh/uv/getting-started/installation/)를 설치합니다. `uv`가 Python 3.12 실행 환경을 만듭니다.
2. 프로젝트 루트의 `setup.bat`을 실행합니다. Python 3.12 가상환경·패키지 설치, `npm ci`, 프론트엔드 빌드를 처리합니다. 기존 `.env`는 덮어쓰지 않습니다. 중간에 Supabase DB 접속 URL을 물으면 공유받은 값을 붙여넣습니다(화면에 보이지 않음). 입력하면 `.env`가 자동 생성됩니다. URL 없이 Enter만 누르면 설정이 멈추며, URL을 넣어야 서버를 켤 수 있습니다.
3. 접속 URL은 루트 `.env`의 `SUPABASE_URL`에 저장되며, 직접 고쳐도 됩니다. `LLM_API_KEY`는 AI 기능을 사용할 때만 설정합니다.
4. `run.bat -SkipBuild`를 실행하고 `http://localhost:8000`에 접속합니다. 화면 파일을 수정했다면 `run.bat`으로 다시 빌드합니다.

팀은 현재 설정된 Supabase DB를 함께 사용합니다. 서버는 API 키 없이 `.env`의 `SUPABASE_URL`에 넣은 **PostgreSQL 접속 URL 하나**로 DB에 직접 연결하고, 연결을 유지해 재사용합니다. 업로드 원본도 Storage 대신 `accident.case_files.content` 칸에 저장합니다.

1. Supabase 대시보드 상단 **Connect** → **Session pooler**의 URI를 복사합니다. 직접 연결(Direct connection) 주소는 IPv6 전용이라 대부분의 PC에서 연결되지 않습니다.
2. URI의 `[YOUR-PASSWORD]`를 DB 비밀번호로 바꿔 `setup.bat`/`run.bat`이 물을 때 붙여넣거나, 루트 `.env`에 `SUPABASE_URL=postgresql://...`로 직접 넣습니다. `run.bat`은 이 값을 그대로 읽어 실행합니다.
3. `SUPABASE_URL`에 예전 `https://프로젝트ID.supabase.co` 주소가 남아 있으면 `run.bat`이 접속 URL을 물어봅니다. 붙여넣은 URL로 연결되면 `.env`에 저장하고, 쓰지 않는 `SUPABASE_SECRET_KEY` 줄은 지웁니다. 비밀번호의 특수문자는 자동으로 URL 인코딩합니다.

이 URL에는 DB 비밀번호가 들어 있고 RLS를 우회하므로 Git에 넣지 말고 신뢰할 수 있는 구성원에게 별도로 전달합니다. 값이 비어 있으면 서버가 시작되지 않습니다. 기록이 각자 컴퓨터에 흩어지지 않도록 로컬 저장으로 넘어가지 않습니다.

사건 표가 예전 구조(게시글 공유·신고 표, 사고일 기준 순번 표 등이 남아 있음)이면 **서버가 처음 켜질 때 사건 데이터를 한 번 초기화**하고 사건 표를 새 구조로 다시 만듭니다. 사건·자료·공유·소통공간 데이터는 지워지고 되돌릴 수 없으며, **로그인 정보(`auth_users`, `auth_sessions`, `auth_social_links`)는 그대로 둡니다.** 로그에 `[저장소] 사건 표가 예전 구조라 사건 데이터를 초기화…`가 한 번 찍힙니다. 끝나면 `accident.case_data_reset` 표에 기록을 남기고, 이 표가 있으면 다시는 초기화하지 않습니다(예전 코드로 켠 서버가 옛 표를 다시 만들어도 사건 데이터는 지워지지 않습니다). 같은 DB를 쓰는 서버 중 가장 먼저 켜진 한 대만 처리합니다. 로컬 SQLite(`DMA_LOCAL_DB=1`)도 같은 방식으로 처리하고 원본 파일 폴더(`backend/.uploads/`)도 지웁니다.

로그인 세션의 7일 미사용 만료를 위해 아래도 한 번 실행합니다. 이 칸이 없으면 `run.bat`이 SQL을 안내하고 서버를 켜지 않습니다.

```sql
alter table accident.auth_sessions add column if not exists last_seen_at timestamptz;
```

새 Supabase 프로젝트를 만들 때에는 `supabase/accident_schema.sql` 전체를 SQL Editor에서 실행합니다. Data API 노출이나 Storage 버킷은 필요하지 않습니다.

`run.bat`의 서버는 `Ctrl+C` 또는 창을 닫으면 종료됩니다. 종료 후에는 키를 누를 때까지 로그 창이 남습니다. `run.bat -SkipBuild`로 화면 빌드를 생략하거나 `run.bat -Port 8001`로 포트를 바꿀 수 있습니다. 같은 포트에 이전 DMA 서버가 남아 있으면 그 서버를 종료하고 새로 켭니다. 다른 프로그램이 포트를 쓰고 있으면 종료하지 않고 안내만 표시합니다. 서버를 켜기 전에 `.env`의 Supabase DB에 연결해 보고 접속 호스트와 왕복 시간을 표시합니다. 연결이 안 되거나 `accident` 스키마가 없으면 서버를 켜지 않고 이유를 보여 줍니다. 사건 표가 예전 구조이면 서버가 켜질 때 사건 데이터를 초기화한다고 미리 알려 줍니다. `run.ps1`도 같은 기능을 제공합니다.

이미 서버가 켜져 있으면 Python 코드 변경 사항은 서버를 다시 실행해야 반영된다. 새 화면에서 사건 등록 시 `이전 버전 서버` 오류가 나오면 기존 서버를 종료하고 위 명령을 다시 실행하거나 `-Port 8001`로 실행한 주소에 접속한다.

직접 켜려면 루트에서 `uv venv --python 3.12 .venv`, `uv pip install --python .venv/Scripts/python.exe -r backend/requirements.txt`를 실행합니다. `frontend` 폴더에서 `npm ci`, `npm run build`를 실행한 뒤, `backend` 폴더에서 `../.venv/Scripts/python.exe -m uvicorn app.main:app --port 8000 --env-file ../.env`로 서버를 켭니다.

## Render 배포와 CI/CD

`main` 브랜치를 Render 웹 서비스 하나로 배포합니다. 설정은 루트 `render.yaml`(Blueprint)에 있습니다. 한 서비스가 프론트엔드를 빌드해 FastAPI와 함께 실행하고, 데이터는 Supabase(PostgreSQL·Auth)에만 저장합니다. Render 서버의 디스크는 재배포 때마다 지워집니다.

1. PR을 올리거나 `main`에 push하면 GitHub Actions(`.github/workflows/ci.yml`)가 백엔드 테스트와 프론트엔드 빌드를 실행합니다. 비밀값 없이 임시 SQLite로 실행됩니다.
2. `main` 커밋의 검사가 모두 통과하면 Render가 그 커밋을 배포합니다(`autoDeployTrigger: checksPass`). 하나라도 실패하면 배포하지 않고 기존 버전이 계속 실행됩니다.
3. `README.md`, `docs/`, `samples/`, `backend/tests/`, `.github/`, Windows 실행 스크립트만 바뀐 커밋은 배포하지 않습니다(`buildFilter`). 커밋 메시지에 `[skip render]`를 넣어도 배포를 건너뜁니다.
4. 배포 후 문제가 생기면 Render 대시보드에서 이전 배포로 되돌립니다. 특정 커밋을 골라 배포하면 자동 배포가 꺼지므로 다시 켭니다.

처음 만들 때는 Render 대시보드 **New → Blueprint**에서 이 저장소를 고릅니다. 서비스 이름, 지역(Frankfurt, 만든 뒤 변경 불가), 플랜(free)은 `render.yaml`에 있습니다. Render가 묻는 값은 아래와 같습니다.

| 변수 | 값 |
|---|---|
| `SUPABASE_URL` | 로컬 `.env`와 같은 Session pooler `postgresql://` 주소. 비어 있거나 연결되지 않으면 서버가 시작되지 않습니다 |
| `SUPABASE_AUTH_URL`, `SUPABASE_ANON_KEY` | 로컬 `.env`와 같은 값 |
| `AUTH_EMAIL_KEY` | **로컬 `.env`와 같은 값**. DB에 저장된 이메일이 이 키로 암호화되어 있습니다 |
| `LLM_API_KEY` | AI 기능에 쓰는 OpenAI 키 |

`AUTH_BASE_URL`은 넣지 않아도 됩니다. 비어 있으면 앱이 Render가 넣어 주는 서비스 주소(`RENDER_EXTERNAL_URL`)를 간편로그인 리다이렉트 주소로 씁니다. 사용자 지정 도메인처럼 다른 주소로 덮어쓸 때만 `AUTH_BASE_URL`을 넣습니다.

배포 주소가 정해지면 Supabase **Authentication → URL Configuration**의 Redirect URLs에 `https://<서비스 이름>.onrender.com/**`를 추가합니다([3. 앱 주소와 리다이렉트](#3-앱-주소와-리다이렉트)). 메일 확인 링크는 Site URL을 쓰므로 배포 사이트에서 메일 로그인을 하려면 Site URL도 배포 주소로 바꿉니다. 그동안은 로컬에서 요청한 메일 링크도 배포 주소로 열립니다.

Free 플랜은 15분 동안 요청이 없으면 잠들고, 깨는 데 약 1분 걸립니다. 발표처럼 항상 켜져 있어야 하면 `render.yaml`의 `plan`을 `0.5c-512mb`(Starter)로 바꿉니다. Render 서버의 기본 시간대는 UTC라서 `TZ=KST-9`로 한국 시간에 맞춥니다. 사고 날짜 검사와 마방 글 작성 시각이 이 시간을 씁니다.

## 폴더

- `render.yaml`: Render 배포 설정(Blueprint)
- `.github/workflows/ci.yml`: PR과 `main` push 검사(백엔드 테스트, 프론트엔드 빌드)
- `backend/app/main.py`: FastAPI 진입점
- `backend/app/api/routes/`: 이메일 로그인·세션, 사건, 분석, 자료, 공유, 공유자 소통공간 API
- `backend/app/services/`: 사건 화면 구성, 사고유형·근인맵·견적 분석, 계산, LLM
- `backend/app/db/`: 저장소 선택, Supabase·SQLite 저장
- `backend/app/data/`: 사고유형·증거 기준 데이터
- `backend/app/db/auth_store.py`, `email_crypto.py`: 로그인 계정·세션과 이메일 암복호화
- `frontend/src/features/session/LoginScreen.jsx`: 이메일 인증·닉네임·간편로그인 연결 화면
- `backend/.uploads/`: SQLite 모드의 원본 파일(버전 관리 제외)
- `frontend/src/App.jsx`: 계정 선택, 첫 화면, 새 사건, 사건 목록
- `frontend/src/pages/`: 사용자 사건·공유 사건 화면
- `frontend/src/features/cases/`: 사건 입력, 자료 추천과 탭별 화면
- `frontend/src/components/`: 여러 화면에서 쓰는 UI 컴포넌트
- `supabase/accident_schema.sql`: 신규 사건 테이블(원본 파일 칸 포함)
- `.env`: 루트 환경 설정(필요할 때 자동 생성, Git 제외)
- `setup.bat`: 로컬 설치와 선택적 DB 접속 URL 입력
- `run.bat`, `run.ps1`: 같은 `.venv`를 사용하는 Windows 실행 스크립트
- `backend/tests/`: 백엔드 기능 테스트

## 확인한 것 / 못한 것
- 확인: 서버 금액 계산(견적 항목 합계와 문서 합계 대조), 화면 표시, 유형 고르기와 확인 버튼.
- 개발 환경에서 확인: Supabase 사건 저장·입력·파일 업로드·교체·다운로드·삭제, 공유 링크, 앱 API에서 목록·상세·파일 다운로드.
- 미확인: 실제 제공자 앱 키를 사용하는 로그인, 외부 LLM 호출, 사용자별 RLS 정책. OAuth 콜백은 제공자 응답 모의 테스트로 확인했습니다.
- 키와 주소는 최상단 `.env`에만 적는다. 코드는 환경변수만 읽으므로 직접 실행할 때 `.env`가 있으면 `--env-file ../.env`로 켜야 설정이 적용된다(python-dotenv 필요).

## 탭메뉴별 파일 매핑
1. 사건 정보
- 화면: frontend/src/features/cases/views/CaseInfoTab.jsx
- 데이터 구성: backend/app/services/created_case.py
- 원본 다운로드: backend/app/api/routes/materials.py

2. 자료 추천
- 화면: frontend/src/features/cases/ChartAnalysis.jsx
- 추가 자료: frontend/src/features/cases/ExtraMaterial.jsx
- 견적서 확인: frontend/src/features/cases/EstimateReview.jsx
- 추천 생성: backend/app/services/chart_analysis.py
- 파일 업로드·교체·삭제: backend/app/api/routes/materials.py

3. 분석 결과
- 화면: frontend/src/features/cases/views/AnalysisResultTab.jsx
- 분석 항목 전환: frontend/src/components/AnalysisTabs.jsx
- 근인맵 화면: frontend/src/components/CauseMap.jsx
- 데이터 구성: backend/app/services/created_case.py
- 근인맵 노드 생성: backend/app/services/causemap_analysis.py
