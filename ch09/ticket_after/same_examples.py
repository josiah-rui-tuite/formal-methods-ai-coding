"""「1人2枚まで」の条件について、同じ申し込みの例を、Z の条件と Python の条件に当てはめて比較する。

Z の条件は fm-out/examples/shop.tex の ApplyB、Python の条件は
fm-out/verify/test_h7_reject_unchanged.py の apply_allowed で、どちらも AI エージェントが書いた物である。
環境変数 CZT_JAR に czt.jar の場所を設定してから、`python same_examples.py` を実行する。
"""

import os
import re
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fm-out" / "verify"))

from test_h7_reject_unchanged import apply_allowed  # noqa: E402

CAP = 3
# （すでに予約した枚数、申し込みの枚数）。same_examples.zin の4つの例と同じ順に並べる。
EXAMPLES = [(0, 2), (1, 1), (1, 2), (2, 1)]


def wrong(held, cap, p, n):
    """すでに予約した枚数を加え忘れた、誤った書き直し。本文の説明のために、わざと誤らせた。"""
    return 1 <= n <= 2 and n <= cap - sum(held.values())


def z_results():
    """ZLive に例を計算させ、例ごとに、最後の申し込みの条件を満たす結果があるかを返す。"""
    folder = HERE / "fm-out" / "examples"
    commands = (folder / "same_examples.zin").read_text(encoding="utf-8")
    done = subprocess.run(
        [os.environ.get("JAVA_EXE", "java"), "-jar", os.environ["CZT_JAR"], "zlive"],
        cwd=folder, input=commands + "\nquit\n", capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=120)
    # ZLive は、命令の結果を「shop> 」に続けて1つずつ表示する。1つの例は「do Init」で始まる。
    kinds = [line.split()[0] for line in commands.splitlines() if line.strip()]
    answers = re.findall(r"^shop> (1:|no more solutions)", done.stdout, re.M)
    if kinds[0] != "load" or len(answers) != len(kinds) - 1:
        sys.exit("ZLive が、すべての例を計算していない。\n" + done.stdout + done.stderr)
    starts = [i for i, kind in enumerate(kinds[1:]) if kind == "do"] + [len(answers)]
    return [answers[end - 1] == "1:" for end in starts[1:]]


def main():
    if "CZT_JAR" not in os.environ:
        sys.exit("環境変数 CZT_JAR に、czt.jar の場所を設定してください。")
    z = z_results()
    if len(z) != len(EXAMPLES):
        sys.exit("same_examples.zin の例の数が、EXAMPLES と違う。")
    word = {True: "満たす", False: "満たさない"}
    print("| すでに予約した枚数 | 申し込みの枚数 | Z の条件 | Python の条件 | わざと誤らせた条件 |")
    print("|---|---|---|---|---|")
    same = True
    for (had, n), z_ok in zip(EXAMPLES, z, strict=True):
        ok, bad = apply_allowed({1: had}, CAP, 1, n), wrong({1: had}, CAP, 1, n)
        same = same and ok == z_ok
        print(f"| {had}枚 | {n}枚 | {word[z_ok]} | {word[ok]} | {word[bad]} |")
    print("\nZ の条件と Python の条件の判定: " + ("すべて一致した" if same else "違う例がある"))
    return 0 if same else 1


if __name__ == "__main__":
    sys.exit(main())
