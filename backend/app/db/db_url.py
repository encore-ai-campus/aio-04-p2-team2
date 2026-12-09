"""The Supabase PostgreSQL connection URL read from SUPABASE_URL in .env."""

from urllib.parse import quote, unquote

ENV_KEY = "SUPABASE_URL"
SCHEMES = ("postgresql://", "postgres://")


def is_postgres_url(url):
    return (url or "").strip().strip('"').strip("'").startswith(SCHEMES)


def normalize(url):
    """Validate the URL and percent-encode a password that has @ : / # and similar characters."""
    url = (url or "").strip().strip('"').strip("'")
    if not url.startswith(SCHEMES):
        raise ValueError(f"{ENV_KEY}에는 Supabase 대시보드 [Connect] > Session pooler의 "
                         "PostgreSQL 접속 URL(postgresql://...)을 넣어 주세요")
    if "[YOUR-PASSWORD]" in url:
        raise ValueError("URL의 [YOUR-PASSWORD] 부분을 DB 비밀번호로 바꿔 주세요")
    scheme, rest = url.split("://", 1)
    if "@" in rest:
        userinfo, host = rest.rsplit("@", 1)
        if ":" in userinfo:
            user, password = userinfo.split(":", 1)
            if unquote(password) == password:  # not encoded yet
                password = quote(password, safe="")
            rest = f"{user}:{password}@{host}"
    return f"{scheme}://{rest}"
