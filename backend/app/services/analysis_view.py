"""[분석 결과] 계산표 결과를 만든다(계산표 대조, analysis_result.py). (분석 담당 파일)

타임라인·근인맵은 created_case.py의 case_view()가 만든다.
"""

from . import calc


def build_analysis(record, snapshot):
    """사건 기록과 저장된 자료(snapshot)로 계산표(calc)를 만든다."""
    data, estimates = snapshot["input"], snapshot["estimates"]
    confirmed_estimate = next((row for row in estimates if row["confirmed_at"]), None)

    # 계산표 · 추정 손해액
    items = confirmed_estimate["items"] if confirmed_estimate else data.get("items", [])
    doc_total = confirmed_estimate["document_total"] if confirmed_estimate else data.get("doc_total")
    calc_result = None
    if items:
        recount = calc.sum_amounts(items)
        diff = doc_total - recount if doc_total is not None else None
        calc_result = {"items": items, "recount": recount, "doc_total": doc_total, "diff": diff,
                       "estimate_date": confirmed_estimate.get("estimate_date") if confirmed_estimate else data.get("estimate_date", ""),
                       "source_file_id": confirmed_estimate["file_id"] if confirmed_estimate else None,
                       "source": "확인한 업로드 견적서" if confirmed_estimate else "기존 입력값",
                       "diff_text": "문서가 많음" if diff is not None and diff > 0 else
                                    ("문서가 적음" if diff is not None and diff < 0 else "차이 없음" if diff == 0 else "문서 합계 미입력"),
                       "note": "사용자가 원본과 대조해 확인한 항목의 합계입니다. 인정액이나 확정 손해액은 아닙니다." if confirmed_estimate else "기존 입력 항목의 합계입니다. 원본 견적서와 대조해 주세요."}

    return {"calc": calc_result}
