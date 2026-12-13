"""금액 계산은 프로그램이 수행하며 AI의 계산을 사용하지 않는다."""
def sum_amounts(items):
    return sum(i["amount"] for i in items)
