"""역대 로또 6/45 당첨 결과를 받아 data/draws.json 으로 정리합니다.

데이터 출처: https://github.com/smok95/lotto (비공식, 동행복권 결과를 JSON으로 제공)
사용법:  python scripts/update_data.py
"""
import json
import sys
import urllib.request
from pathlib import Path

SRC = "https://smok95.github.io/lotto/results/all.json"
OUT = Path(__file__).resolve().parent.parent / "data" / "draws.js"


def load(source):
    if source.startswith("http"):
        req = urllib.request.Request(source, headers={"User-Agent": "lotto-analysis-script"})
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode("utf-8"))
    return json.loads(Path(source).read_text(encoding="utf-8"))


def main():
    raw = load(sys.argv[1] if len(sys.argv) > 1 else SRC)
    rows = []
    for d in sorted(raw, key=lambda x: x["draw_no"]):
        nums = sorted(int(n) for n in d["numbers"])
        bonus = int(d["bonus_no"])
        # 데이터 검증: 1~45 사이 서로 다른 6개 + 보너스
        assert len(nums) == 6 and len(set(nums)) == 6, d["draw_no"]
        assert all(1 <= n <= 45 for n in nums + [bonus]), d["draw_no"]
        assert bonus not in nums, d["draw_no"]
        div = (d.get("divisions") or []) + [{}] * 5
        rows.append([
            d["draw_no"], d["date"][:10], *nums, bonus,
            int(div[0].get("winners", 0)),   # 1등 당첨자 수
            int(div[0].get("prize", 0)),     # 1등 1인당 당첨금
            int(div[1].get("prize", 0)),     # 2등 1인당 당첨금
            int(div[2].get("prize", 0)),     # 3등 1인당 당첨금
            int(d.get("total_sales_amount", 0)),  # 총 판매액
        ])
    nos = [r[0] for r in rows]
    assert nos == list(range(1, len(nos) + 1)), "회차가 비어 있음"
    OUT.parent.mkdir(parents=True, exist_ok=True)
    # 서버 없이(파일 더블클릭으로도) 열 수 있게 JS 파일로 저장
    OUT.write_text(
        "window.LOTTO_DATA = " + json.dumps({
            "source": "https://github.com/smok95/lotto",
            "fields": ["no", "date", "n1", "n2", "n3", "n4", "n5", "n6", "bonus", "w1", "p1", "p2", "p3", "sales"],
            "draws": rows,
        }, ensure_ascii=False, separators=(",", ":")) + ";\n",
        encoding="utf-8",
    )
    print(f"{len(rows)}회 저장 완료 (1회 ~ {rows[-1][0]}회, 마지막 추첨일 {rows[-1][1]}) -> {OUT}")


if __name__ == "__main__":
    main()
