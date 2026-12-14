"""[사고 경위 맵] 가운데 원반의 사고 그림을 프로그램이 짜는 곳 (분석 담당 파일). AI를 쓰지 않는다.

- 도로 모양과 A·B 차의 배치·경로는 고른 기준표 도표의 구도를 따른다. 책의 그림을 옮기지 않고 단순 도형으로 새로 그린다.
- 그림 전체의 방위는 사고 경위에서 뽑은 방위(scene_agent)로 돌린다. 방위가 없으면 "방위 미확인"으로 두고 돌리지 않는다.
- 2026-12-10 대표님 결정: 충돌 직전 진행 경로(화살표) + 충돌 지점(×) 한 장.
좌표: 원반 가운데가 (0,0), 반지름 약 90, 아래쪽이 +y. 도표 구도에서는 A 차가 위(북)로 간다.
"""

import math

HEADING_DEG = {"북": 0, "북동": 45, "동": 90, "남동": 135, "남": 180, "남서": 225, "서": 270, "북서": 315}


def _rect(x1, y1, x2, y2, kind="road"):
    return {"kind": kind, "points": [[x1, y1], [x2, y1], [x2, y2], [x1, y2]]}


def _line(points):
    return {"points": points}


CROSS = [_rect(-24, -100, 24, 100), _rect(-100, -24, 100, -24 + 48)]

# 앱 도표 번호 -> 구도. move는 그 역할의 도표상 움직임. path는 충돌 직전 경로, stop은 서 있는 차의 자리.
TEMPLATES = {
    "차3-6": {"roads": CROSS, "lines": [_line([[0, -100], [0, -24]]), _line([[0, 24], [0, 100]])],
              "A": {"move": "직진", "heading": 0, "path": [[12, 62], [12, 8]]},
              # 차3 묶음은 "상대차량이 측면 방향에서 진입"(인정기준 182쪽): B는 왼쪽 옆 도로에서 와서 좌회전한다.
              "B": {"move": "좌회전", "heading": 90, "path": [[-62, 12], [-18, 12], [2, 6], [9, -2]]},
              "impact": [12, 0]},
    "차11-2": {"roads": [_rect(-40, -100, 40, 100), _rect(-100, -24, 100, 24)],
               "lines": [_line([[0, 24], [0, 100]]), _line([[17, 24], [17, 100]])],
               "A": {"move": "직진", "heading": 0, "path": [[8, 62], [8, 8]]},
               "B": {"move": "좌회전", "heading": 0, "path": [[28, 62], [28, 34], [17, 12], [10, 2]]},
               "impact": [8, 0]},
    "245": {"roads": [_rect(-30, -100, 30, 100)], "lines": [],
            "A": {"move": "직진", "heading": 0, "path": [[0, 62], [0, 16]]},
            "B": {"move": "정차", "heading": 0, "stop": [0, -12]},
            "impact": [0, 4]},
    "253": {"roads": [_rect(-30, -100, 30, 100)], "lines": [],
            "A": {"move": "직진", "heading": 0, "path": [[0, 62], [0, 18]]},
            "B": {"move": "직진", "heading": 0, "path": [[0, -8], [0, -50]]},
            "impact": [0, 6]},
    "255": {"roads": [_rect(-30, -100, 30, 100), _rect(30, -100, 46, 100, "shoulder")], "lines": [_line([[30, -100], [30, 100]])],
            "A": {"move": "정차", "heading": 0, "stop": [38, -10]},
            "B": {"move": "직진", "heading": 0, "path": [[14, 62], [14, 40], [34, 16]]},
            "impact": [37, 6]},
    "차51-1": {"roads": [_rect(-22, -100, 22, 100), _rect(22, -44, 66, -2, "stall"), _rect(22, -2, 66, 40, "stall")], "lines": [],
               "A": {"move": "직진", "heading": 0, "path": [[-8, 62], [-8, -2]]},
               "B": {"move": "출차", "heading": 270, "path": [[50, -22], [2, -16]]},
               "impact": [-6, -14]},
    "252-2": {"roads": [_rect(-45, -100, 45, 100)], "lines": [_line([[-15, -100], [-15, 100]]), _line([[15, -100], [15, 100]])],
              "A": {"move": "진로변경", "heading": 0, "path": [[-30, 62], [-30, 30], [-6, -8]]},
              "B": {"move": "진로변경", "heading": 0, "path": [[30, 62], [30, 30], [6, -8]]},
              "impact": [0, -14]},
}


def _rot(point, deg):
    """화면 좌표(아래가 +y)에서 시계 방향으로 deg만큼 돌린다."""
    t = math.radians(deg)
    x, y = point
    return [round(x * math.cos(t) - y * math.sin(t), 1), round(x * math.sin(t) + y * math.cos(t), 1)]


def _gap(a, b):
    d = abs(a - b) % 360
    return min(d, 360 - d)


def compose(chart_no, our_side, draft):
    """draft는 scene_agent.run()의 결과(없으면 None). our_side는 갑의 자리("A"/"B"/"")."""
    template = TEMPLATES.get(chart_no or "")
    if not template:
        return {"status": "도표 없음", "message": "기준표 구도가 있는 사고 유형(도표)을 고르면 원반에 사고 그림을 그립니다."}
    party = {"A": "갑" if our_side == "A" else "을", "B": "을" if our_side == "A" else "갑"} if our_side in ("A", "B") else {}
    party_label = {"A": "내 차" if our_side == "A" else "상대 차", "B": "상대 차" if our_side == "A" else "내 차"} if our_side in ("A", "B") else {}
    found = {v["party"]: v for v in (draft or {}).get("vehicles", [])}
    notes = []

    # 방위: 갑·을 중 방위가 글에 있는 차로 그림 전체를 돌린다. A 차를 먼저 본다.
    turns = []
    for role in ("A", "B"):
        vehicle = found.get(party.get(role))
        if vehicle and vehicle["heading"] in HEADING_DEG:
            turns.append((role, (HEADING_DEG[vehicle["heading"]] - template[role]["heading"]) % 360, vehicle))
    rotation, north_known = (turns[0][1], True) if turns else (0, False)
    if not party:
        notes.append("[과실비율 추정]에서 내 차의 자리(A·B)를 고르지 않아 방위를 정하지 못했습니다. 그림은 도표 구도대로 A가 위로 갑니다.")
    elif not turns:
        notes.append("사고 경위에 방위(북쪽, 남향 등)가 없어 방위를 정하지 못했습니다. 그림은 도표 구도대로 A가 위로 갑니다.")
    if len(turns) == 2 and _gap(turns[0][1], turns[1][1]) > 45:
        notes.append(f"내 차·상대 차의 방위({turns[0][2]['heading']}, {turns[1][2]['heading']})가 도표 구도와 서로 맞지 않습니다. A 차 기준으로 그렸습니다. 확인 필요.")

    vehicles = []
    for role in ("A", "B"):
        spec = template[role]
        who = party.get(role, "")
        who_label = party_label.get(role, "")
        vehicle = found.get(who)
        if "path" in spec:
            path = [_rot(p, rotation) for p in spec["path"]]
            first, second = spec["path"][0], spec["path"][1]
            face = (math.degrees(math.atan2(second[0] - first[0], first[1] - second[1])) + rotation) % 360
            at = path[0]
        else:
            path, at, face = [], _rot(spec["stop"], rotation), (spec["heading"] + rotation) % 360
        row = {"role": role, "party": who, "label": f"{who_label}({role})" if who_label else role, "path": path, "at": at,
               "face": round(face), "move": spec["move"], "state": "미확정",
               "basis": {"doc": vehicle["doc"], "quote": vehicle["quote"], "heading": vehicle["heading"], "move": vehicle["move"]}
               if vehicle else None}
        if vehicle and vehicle["move"] not in ("미상", spec["move"]):
            notes.append(f"{row['label']}: 사고 경위의 움직임({vehicle['move']})이 도표의 {role} 역할({spec['move']})과 다릅니다. 내 차의 자리나 사고 유형을 확인해 주세요.")
        vehicles.append(row)

    return {"status": "그림", "chart_no": chart_no, "rotation": rotation, "north_known": north_known,
            "roads": [{"kind": r["kind"], "points": [_rot(p, rotation) for p in r["points"]]} for r in template["roads"]],
            "lines": [{"points": [_rot(p, rotation) for p in line["points"]]} for line in template["lines"]],
            "vehicles": vehicles, "impact": _rot(template["impact"], rotation), "notes": notes,
            "basis": "도로 모양·배치: 기준표 도표 구도(단순 도형으로 새로 그림) · 방위: " +
                     ("사고 경위 글" if north_known else "미확인") + " · 사진·영상 근거는 키가 생긴 뒤"}
