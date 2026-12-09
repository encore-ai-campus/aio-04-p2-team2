"""Development accounts used until real login is implemented. No passwords."""

DEV_ACCOUNTS = [
    {"id": "dev1", "name": "테스트 사용자 1", "email": "dev1@dma.local"},
    {"id": "dev2", "name": "테스트 사용자 2", "email": "dev2@dma.local"},
    {"id": "dev3", "name": "테스트 사용자 3", "email": "dev3@dma.local"},
]

ACCOUNTS_BY_ID = {account["id"]: account for account in DEV_ACCOUNTS}
