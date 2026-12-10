# DMA 사고 자료 대시보드

기술: React(화면) / FastAPI(서버, 계산) / Supabase PostgreSQL(신규 사건·원본 파일 저장, 접속 URL로 직접 연결) / 선택적 외부 LLM API.
현재는 로그인 대신 비밀번호 없는 개발용 계정 3개(`테스트 사용자 1~3`)로 사건을 구분합니다. 실제 사건 자료나 개인정보를 입력하지 마세요. 이메일·비밀번호 로그인과 카카오·네이버·구글 간편가입은 추후 작업입니다.

## 개발용 계정

첫 화면에서 계정을 고르면 `dma_dev_user` 쿠키에 저장되어 새로고침해도 유지되고, 상단 표시줄의 [계정 바꾸기]로 바꿀 수 있습니다. 계정을 고르기 전에는 `/api/cases` 경로가 401을 돌려줍니다. 새 사건에는 만든 계정이 `owner_id`로 저장되고, 사건 목록에는 그 계정으로 만든 사건만 보입니다. 소유자가 없는 사건(계정 기능 이전 코드로 만든 사건)이 있으면 모든 계정에 ‘공용’으로 보입니다. 다른 계정의 사건 API는 403을 돌려줍니다. 공유 링크(`/api/shared/{token}`)는 계정 없이 열립니다.

- 계정 목록: `backend/app/data/dev_accounts.py`
- 현재 사용자와 사건 접근 검사: `backend/app/api/session.py` (로그인 구현 시 `current_user()`만 실제 인증으로 바꿉니다)
- 계정 선택 화면과 상단 표시줄: `frontend/src/features/session/DevSession.jsx`

첫 화면에서 새 사건을 만들거나 기존 사건 목록을 열 수 있습니다. 상단은 대시보드·사건 정보·자료 추천·분석 결과·사건 공유의 5개 탭입니다. 타임밴드·계산표·근인맵은 [분석 결과]에서 전환하며, 하단 타임라인은 유지됩니다. 마방은 사건 상단의 별도 버튼으로 엽니다. `.env`의 `SUPABASE_URL`에 PostgreSQL 접속 URL이 있으면 새 사건, 입력값, 파일과 업로드 원본을 Supabase PostgreSQL의 `accident` 스키마에 저장합니다. 연결값이 없으면 기존 로컬 SQLite와 `backend/.uploads/`를 사용합니다.

## 신규 사건 시험

1. 사고일 `2026-11-17`, 사건명 `교차로 접촉 샘플`로 새 사건을 만듭니다. 사건 번호는 사고일과 고유 번호를 조합해 `20261117-XXXXXXXXXX` 형식으로 표시합니다.
2. 대시보드에서 [사건 정보·유형 선택]을 열고 [수정]을 누릅니다. `samples/사고경위_예시.txt`를 선택하거나 본문을 붙여넣고 [AI로 사건 정보 채우기]를 누르세요. 사고경위서, 보험사 사고접수 내역, 교통사고사실확인원을 한 번에 선택할 수 있습니다. PDF·PNG·JPG·UTF-8 TXT의 내용을 OpenAI로 보내 서류를 분류하고 사고 경위·장소·시각처럼 확인 가능한 항목을 채웁니다. 기존 입력과 서류마다 다른 값은 자동으로 덮어쓰지 않습니다. 확인 후 [사고 내용 저장]을 누르면 저장한 사건 정보가 표시됩니다.
3. 판단에 필요한 추가 정보가 있으면 알고 있는 사실을 먼저 선택합니다. 같은 [사고유형 선택] 영역에서 AI 추천을 받거나 도표를 직접 고를 수 있습니다. 해당 도표가 없으면 [해당 도표 없음 · 담당자 검토]를 선택합니다.
4. 유형 선택 후 자동으로 [자료 추천]으로 이동합니다. 추천 자료 옆에서 업로드하거나, [추가 자료]에서 제목을 정해 파일을 올립니다. 유형 변경 시 새 추천 목록에서 빠지는 기존 파일이 있으면 파일명과 함께 확인창이 표시됩니다. 파일은 삭제되지 않고 제외 자료로 보관됩니다.
5. 추정 손해액을 확인하려면 추천 자료의 E16 수리견적서에 원본(`samples/견적서_예시.txt` 사용 가능)을 올리고, 아래 [견적서 확인]에서 항목·금액을 원본과 대조해 저장합니다. UTF-8 TXT와 텍스트 PDF는 초안을 추출합니다. 스캔 PDF·이미지는 수동 확인 입력이 필요합니다. 확인 전 초안은 계산표에 반영하지 않습니다.
6. [분석 결과]의 근인맵은 사고 경위 문장의 사건 단계를 나눈 초안입니다. 업로드 자료는 관련 노드에 ‘내용 대조 전’으로 연결되며, [내용 확인]은 사용자의 확인 상태로 저장됩니다. 사고 경위나 연결 자료가 바뀌면 해당 노드의 확인 상태는 다시 미확정이 됩니다.
7. [사건 정보]에서 파일과 해시를, 대시보드와 [분석 결과]에서 입력값에 따른 대조·타임밴드·계산표·근인맵을 확인합니다. 새로고침 후에도 저장값이 남습니다.

TXT·PDF·PNG·JPG 파일은 10MB, MP4·MOV 영상은 100MB까지 올릴 수 있습니다. 유형 선택 전에는 업로드할 수 없습니다. 파일은 원본 바이트의 SHA-256과 함께 저장하고 다운로드할 수 있습니다. [자료 추천]에는 선택된 유형의 자료만 표시하고, 같은 종류의 자료는 한 번만 표시됩니다. 추천 자료 옆에서 업로드·교체·삭제·다운로드할 수 있으며, 추가 자료는 제목 수정도 가능합니다. 교체 시 파일 ID와 자료 종류는 유지하고 파일명·내용·해시는 갱신됩니다. 사고 경위나 장소를 바꾸면 수동 확인 사실이 초기화됩니다.

사고유형 추천 버튼은 `LLM_API_KEY`가 설정되어 있으면 AI가 구조화된 도표 후보 중에서 제안합니다. 키가 없거나 호출에 실패하면 화면에 **규칙 기반**이라고 표시하고, 입력 문장 단서와 도표 적용 조건에서 후보와 추가 질문을 만듭니다. 어느 경우에도 사용자가 유형을 선택해야 자료 추천과 업로드가 시작됩니다.

도표 후보는 손해보험협회 공식 도표 중 수동으로 색인한 일부(현재 7건)를 대상으로 합니다. 문장에서 언급되지 않은 신호·차로·차량 상태는 미상이며, 후보가 나오더라도 적용 조건과 공식 원문을 확인해야 합니다. 추천 자료는 선택된 유형의 사실을 확인하기 위한 서비스 제안이며 공식 필수 제출 목록이 아닙니다. 공식 PDF·도표 원문은 저장하지 않고 도표 링크만 제공합니다. 이미지·스캔 PDF의 OCR은 아직 없고, 신규 사건의 추정 비율은 제시하지 않습니다.

[사건 공유]에서 읽기 전용 링크를 만들면 공유 화면에서 모든 탭을 열람하고 자료를 다운로드할 수 있습니다. 공유 화면과 `/api/shared/{token}` 경로에는 수정 API가 없고 링크 취소가 가능합니다. 이 링크는 실제 개인정보 공유에 사용하지 마세요.

## Git에서 받은 뒤 로컬 실행

1. Windows에 [Node.js](https://nodejs.org/)와 [uv](https://docs.astral.sh/uv/getting-started/installation/)를 설치합니다. `uv`가 Python 3.12 실행 환경을 만듭니다.
2. 프로젝트 루트의 `setup.bat`을 실행합니다. Python 3.12 가상환경·패키지 설치, `npm ci`, 프론트엔드 빌드를 처리합니다. 기존 `.env`는 덮어쓰지 않습니다. 중간에 Supabase DB 접속 URL을 물으면 공유받은 값을 붙여넣습니다(화면에 보이지 않음). 입력하면 `.env`가 자동 생성됩니다. Enter만 누르면 `.env` 없이 로컬 SQLite를 씁니다.
3. 접속 URL은 루트 `.env`의 `SUPABASE_URL`에 저장되며, 직접 고쳐도 됩니다. `LLM_API_KEY`는 AI 기능을 사용할 때만 설정합니다.
4. `run.bat -SkipBuild`를 실행하고 `http://localhost:8000`에 접속합니다. 화면 파일을 수정했다면 `run.bat`으로 다시 빌드합니다.

팀은 현재 설정된 Supabase DB를 함께 사용합니다. 서버는 API 키 없이 `.env`의 `SUPABASE_URL`에 넣은 **PostgreSQL 접속 URL 하나**로 DB에 직접 연결하고, 연결을 유지해 재사용합니다. 업로드 원본도 Storage 대신 `accident.case_files.content` 칸에 저장합니다.

1. Supabase 대시보드 상단 **Connect** → **Session pooler**의 URI를 복사합니다. 직접 연결(Direct connection) 주소는 IPv6 전용이라 대부분의 PC에서 연결되지 않습니다.
2. URI의 `[YOUR-PASSWORD]`를 DB 비밀번호로 바꿔 `setup.bat`/`run.bat`이 물을 때 붙여넣거나, 루트 `.env`에 `SUPABASE_URL=postgresql://...`로 직접 넣습니다. `run.bat`은 이 값을 그대로 읽어 실행합니다.
3. `SUPABASE_URL`에 예전 `https://프로젝트ID.supabase.co` 주소가 남아 있으면 `run.bat`이 접속 URL을 물어봅니다. 붙여넣은 URL로 연결되면 `.env`에 저장하고, 쓰지 않는 `SUPABASE_SECRET_KEY` 줄은 지웁니다. 비밀번호의 특수문자는 자동으로 URL 인코딩합니다.

이 URL에는 DB 비밀번호가 들어 있고 RLS를 우회하므로 Git에 넣지 말고 신뢰할 수 있는 구성원에게 별도로 전달합니다. 값이 비어 있으면 앱은 각자의 로컬 SQLite에 저장하므로 공유 사건 목록이 보이지 않습니다. 개발용 계정은 비밀번호 없이 쿠키 값만으로 구분하므로 서버를 외부에 공개하지 마세요.

이미 쓰던 프로젝트는 원본 파일 칸 추가를 위해 팀에서 한 사람이 SQL Editor에서 아래를 한 번 실행합니다. 실행 전에는 파일 업로드·다운로드가 실패합니다.

```sql
alter table accident.case_files add column if not exists content bytea;
alter table accident.case_files alter column storage_path drop not null;
```

새 Supabase 프로젝트를 만들 때에는 `supabase/accident_schema.sql` 전체를 SQL Editor에서 실행합니다. Data API 노출이나 Storage 버킷은 필요하지 않습니다.

기존 로컬 SQLite 사건을 Supabase로 복사할 때는 `.venv/Scripts/python.exe backend/scripts/migrate_sqlite_to_supabase.py`로 대상 수를 확인하고 `--apply`를 붙여 복사합니다. 로컬 원본은 유지됩니다.

`run.bat`의 서버는 `Ctrl+C` 또는 창을 닫으면 종료됩니다. 종료 후에는 키를 누를 때까지 로그 창이 남습니다. `run.bat -SkipBuild`로 화면 빌드를 생략하거나 `run.bat -Port 8001`로 포트를 바꿀 수 있습니다. 같은 포트에 이전 DMA 서버가 남아 있으면 그 서버를 종료하고 새로 켭니다. 다른 프로그램이 포트를 쓰고 있으면 종료하지 않고 안내만 표시합니다. 서버를 켜기 전에 `.env`의 Supabase DB에 연결해 보고 접속 호스트와 왕복 시간을 표시합니다. 연결이 안 되거나 `accident` 스키마가 없으면 서버를 켜지 않고 이유를 보여 주며, 원본 파일 칸(`content`)이 없으면 실행할 SQL을 안내합니다. `run.ps1`도 같은 기능을 제공합니다.

이미 서버가 켜져 있으면 Python 코드 변경 사항은 서버를 다시 실행해야 반영된다. 새 화면에서 사건 등록 시 `이전 버전 서버` 오류가 나오면 기존 서버를 종료하고 위 명령을 다시 실행하거나 `-Port 8001`로 실행한 주소에 접속한다.

직접 켜려면 루트에서 `uv venv --python 3.12 .venv`, `uv pip install --python .venv/Scripts/python.exe -r backend/requirements.txt`를 실행합니다. `frontend` 폴더에서 `npm ci`, `npm run build`를 실행한 뒤, `backend` 폴더에서 `../.venv/Scripts/python.exe -m uvicorn app.main:app --port 8000 --env-file ../.env`로 서버를 켭니다.

## 폴더

- `backend/app/main.py`: FastAPI 진입점
- `backend/app/api/routes/`: 개발용 계정, 사건, 분석, 자료, 공유, 마방 API
- `backend/app/services/`: 사건 화면 구성, 사고유형·근인맵·견적 분석, 계산, LLM
- `backend/app/db/`: 저장소 선택, Supabase·SQLite 저장
- `backend/app/data/`: 사고유형·증거 기준 데이터, 개발용 계정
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
- `backend/scripts/migrate_sqlite_to_supabase.py`: 기존 SQLite 사건을 Supabase로 복사

## 확인한 것 / 못한 것
- 확인: 서버 계산(12분, 5,000원, 5일), 화면 표시, 유형 고르기와 확인 버튼.
- 개발 환경에서 확인: Supabase 사건 저장·입력·파일 업로드·교체·다운로드·삭제, 공유 링크, 로컬 사건 이전, 앱 API에서 목록·상세·파일 다운로드.
- 미확인: 외부 LLM 호출, 실제 로그인과 사용자별 RLS 정책.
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
