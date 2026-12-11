"""과실비율 인정기준(2023.6) PDF에서 도표 전체 표를 뽑아 app/data/ratio_book.json으로 저장한다 (분석 담당, 한 번 돌리는 도구).

AI를 쓰지 않는다. 도표 쪽에 인쇄된 글자(도표 번호, 제목, A·B 역할, 기본 과실비율, 옛 번호)를 그대로 옮긴다.
- 대상: 자동차와 자동차(차), 자동차와 자전거(거). 보행자(보) 도표는 번호 꼴이 달라 아직 넣지 않는다(팀 미팅에서 결정).
- 한 도표 안에 (가)(나)(다) 경우가 나뉜 도표는 경우마다 한 줄로 저장한다. 번호는 "차12-1(가)" 꼴.
- 쪽은 책에 인쇄된 쪽(PDF 쪽 - 1).
실행(PyMuPDF가 있는 파이썬): python tools/extract_ratio_book.py "<PDF 경로>"
"""

import json
import re
import sys
from pathlib import Path

import fitz  # PyMuPDF

OUT = Path(__file__).resolve().parents[1] / "app" / "data" / "ratio_book.json"
NUMBER = re.compile(r"(차|거)\d+-\d+")
VARIANT = re.compile(r"\(\s*(가|나|다|라|마)\s*\)\s*([^()]*)")
FIRST = re.compile(r"\(\s*(?:가|나|다|라|마)\s*\)")


def _roles(lines, start):
    """(A)·(B) 줄과 그 아래 경우 설명 줄을 모은다."""
    a_lines, b_lines, cur = [], [], None
    for line in lines[start:start + 14]:
        if line.startswith("기본 과실비율"):
            break
        if line.startswith("(A)"):
            cur = a_lines
        elif line.startswith("(B)"):
            cur = b_lines
        if cur is not None:
            cur.append(line)
    return a_lines, b_lines


def _role(role_lines, side):
    """역할 이름: "(A)" 뒤 글에서 첫 경우 표시 "(가)" 앞까지. 경우 표시로 바로 시작하면 "경우별"."""
    text = re.sub(rf"^\({side}\)\s*", "", role_lines[0])
    head = FIRST.split(text)[0].strip()
    return head or "경우별(아래 경우 참고)"


def _ratios(lines, start):
    """"기본 과실비율" 아래의 A·B 숫자를 순서대로 모은다. 경우가 나뉘면 (가)(나)… 수만큼 A가 먼저, B가 뒤에 온다."""
    try:
        k = next(i for i in range(start, min(start + 20, len(lines))) if lines[i].startswith("기본 과실비율"))
    except StopIteration:
        return [], []
    a_vals, b_vals = [], []
    for line in lines[k + 1:k + 20]:
        for side, value in re.findall(r"([AB])\s*(\d+)", line):
            (a_vals if side == "A" else b_vals).append(int(value))
        if line.startswith("과") or line.startswith("①"):
            break
    return a_vals, b_vals


def _group(lines):
    """같은 쪽 앞부분의 분류 제목, 예: "(2) 주정차 차량 추돌사고 [차42]"."""
    for line in lines[:12]:
        if re.search(r"\[(차|거)\d+\]", line):
            return re.sub(r"\s+", " ", line).strip()
    return ""


def extract(pdf_path):
    doc = fitz.open(pdf_path)
    rows, seen, group = [], set(), ""
    for i in range(len(doc)):
        lines = [l.strip() for l in doc[i].get_text().splitlines()]
        group = _group(lines) or group
        for k, line in enumerate(lines[:40]):
            if not NUMBER.fullmatch(line) or line in seen:
                continue
            a_lines, b_lines = _roles(lines, k + 1)
            if not a_lines or not b_lines:
                continue
            seen.add(line)
            text = "\n".join(lines)
            old = re.search(r"舊\s*([0-9\-,\s]+?)\s*기준", text)
            a_vals, b_vals = _ratios(lines, k + 1)
            base = {"chart": line, "kind": "자동차" if line.startswith("차") else "자전거", "group": group,
                    "title": lines[k + 1], "page": i, "old": re.findall(r"\d+(?:-\d+)?", old.group(1)) if old else [],
                    "a_role": _role(a_lines, "A"), "b_role": _role(b_lines, "B")}
            a_text = re.sub(r"^\(A\)\s*", "", " ".join(a_lines))
            b_text = re.sub(r"^\(B\)\s*", "", " ".join(b_lines))
            a_notes = dict(VARIANT.findall(a_text))
            b_notes = dict(VARIANT.findall(b_text))
            keys = list(a_notes) or list(b_notes)
            if len(a_vals) == 1 and len(b_vals) == 1 and not keys:
                rows.append({**base, "variant": "", "a": a_vals[0], "b": b_vals[0]})
            elif keys and len(a_vals) == len(b_vals) == len(keys):
                for key, a, b in zip(keys, a_vals, b_vals):
                    note = " / ".join(x for x in (a_notes.get(key, "").strip(), b_notes.get(key, "").strip()) if x)
                    rows.append({**base, "chart": f"{line}({key})", "variant": note, "a": a, "b": b})
            else:
                rows.append({**base, "variant": "", "a": None, "b": None, "note": "기본 비율을 읽지 못함 · 책 확인 필요"})
            break
    return rows


if __name__ == "__main__":
    rows = extract(sys.argv[1])
    OUT.write_text(json.dumps({"book": "손해보험협회 「자동차사고 과실비율 인정기준」(2023.6)", "rows": rows},
                              ensure_ascii=False, indent=1), encoding="utf-8")
    bad = [r["chart"] for r in rows if r["a"] is None or r["a"] + r["b"] != 100]
    print(f"{len(rows)}줄 저장 -> {OUT}. 기본 비율 확인 필요: {len(bad)} {bad[:20]}")
