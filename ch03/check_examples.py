"""Z の記述に例を当てはめ、期待する結果と ZLive の結果を照合して、表を表示する。

使い方: python check_examples.py <例のファイル.zin>
環境変数: CZT_JAR（czt.jar の場所）、JAVA_EXE（java の場所。PATH にあれば省略できる）

例のファイルは、1行目を load <Z のファイル>.tex とし、その後に、次の3行を例の数だけ書く。

    # 例: すでに1枚買った人が、もう1枚注文する
    # 期待: held' = {1: 2, 2: 0}
    do [ BuyInTotal | held = \\{ 1 \\mapsto 1 , 2 \\mapsto 0 \\} \\land p? = 1 \\land n? = 1 ]

条件を満たす結果が無いことを期待する例では、「# 期待: 結果なし」と書く。
表に Z の名前の代わりに表示する言葉は、「# 言葉: held' = 注文の後の購入枚数」や
「# 言葉: 1番 = 注文する人」のように書く。言葉の無い名前は、表に表示しない。
すべての例が期待と一致したときだけ、終了コード 0 を返す。
"""

import os
import re
import subprocess
import sys
from pathlib import Path

NONE = "結果なし"


def java(*arguments, text=None, folder=None):
    jar = os.environ.get("CZT_JAR")
    if not jar or not Path(jar).is_file():
        sys.exit("czt.jar が見つかりません。環境変数 CZT_JAR に場所を設定してください。")
    command = [os.environ.get("JAVA_EXE", "java"), "-Duser.language=en",
               "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-Dstderr.encoding=UTF-8",
               "-jar", str(Path(jar).resolve()), *arguments]
    try:
        done = subprocess.run(command, input=text, cwd=folder, capture_output=True,
                              encoding="utf-8", errors="replace", timeout=120)
    except FileNotFoundError:
        sys.exit("java が見つかりません。環境変数 JAVA_EXE に場所を設定してください。")
    except subprocess.TimeoutExpired:
        sys.exit("CZT の処理が120秒以内に終わらなかったので、停止しました。")
    return done.stdout, done.stderr


def read_examples(path):
    """(Z のファイル, [(例, 期待, 入力する行)], 言葉) を返す。"""
    spec, examples, words, title, expected = None, [], {}, None, None
    for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        line = line.strip()
        if match := re.match(r"load\s+(\S+)$", line):
            if spec:
                sys.exit(f"{number}行目: load は1回だけ書いてください。")
            spec = path.parent / match[1]
        elif match := re.match(r"#\s*言葉\s*[:：]\s*(\S+)\s*=\s*(.+)", line):
            words[match[1]] = match[2]
        elif match := re.match(r"#\s*例\s*[:：]\s*(.+)", line):
            title = match[1]
        elif match := re.match(r"#\s*期待\s*[:：]\s*(.+)", line):
            expected = match[1]
        elif line.startswith("do "):
            if not (title and expected):
                sys.exit(f"{number}行目: do の前に「# 例:」と「# 期待:」の行を書いてください。")
            if expected != NONE and "=" not in expected:
                sys.exit(f"{number}行目: 期待は「名前 = 値」か「{NONE}」と書いてください。")
            examples.append((title, expected, line))
            title = expected = None
        elif line and not line.startswith("#"):
            sys.exit(f"{number}行目: 読み取ることができない行です: {line}")
    if title or expected:
        sys.exit("最後の例に do の行がありません。")
    if not spec or not examples:
        sys.exit("load の行か、例がありません。")
    if not spec.is_file():
        sys.exit(f"Z のファイルがありません: {spec}")
    return spec, examples, words


def simplify(value):
    r"""\{ ( 2 , 0 ) , ( 1 , 2 ) \} を {1: 2, 2: 0} の形にする。ほかの値は空白だけをそろえる。"""
    pairs = re.findall(r"\( (-?\d+) , (-?\d+) \)", value)
    if pairs:
        return "{" + ", ".join(f"{a}: {b}" for a, b in sorted(pairs, key=lambda p: int(p[0]))) + "}"
    return " ".join(value.replace("\\{", "{").replace("\\}", "}").split())


def read_answer(text):
    """ZLive の1回の答えを、値の辞書にする。結果が無ければ None、読み取れなければ文字列を返す。"""
    text = " ".join(text.replace("\\\\", " ").split())
    if "ERROR" in text or "type error" in text:
        return text
    if match := re.search(r"\\lblot (.*?) \\rblot", text):
        parts = re.split(r"(?:^|, )(\w+[?!']?) == ", match[1])
        return {name: simplify(value) for name, value in zip(parts[1::2], parts[2::2], strict=True)}
    return None if "no more solutions" in text else text


def matches(expected, answer):
    for item in re.split(r"\s*[、;]\s*", expected):
        name, _, value = item.partition("=")
        wanted, actual = "".join(value.split()), "".join(answer.get(name.strip(), "").split())
        if wanted.startswith("{") and ":" in wanted:
            if sorted(wanted.strip("{}").split(",")) != sorted(actual.strip("{}").split(",")):
                return False
        elif wanted != actual:
            return False
    return True


def show(values, words):
    """名前と値を、「# 言葉:」で決めた言葉で書く。言葉が1つも無ければ、Z の名前のまま書く。"""
    parts = []
    for name, value in values.items():
        if words and name not in words:
            continue
        for key, number in re.findall(r"(-?\d+): (-?\d+)", value):
            if f"{key}番" in words:
                value = value.replace(f"{key}: {number}", f"{words[f'{key}番']} {number}")
        if name in words:
            parts.append(words[name] + ": " + value.strip("{}").replace(", ", "、"))
        else:
            parts.append(f"{name} = {value}")
    return "、".join(parts) if not words else "。".join(parts)


def show_expected(expected, words):
    if expected == NONE:
        return NONE
    items = (item.partition("=") for item in re.split(r"\s*[、;]\s*", expected))
    return show({name.strip(): value.strip() for name, _, value in items}, words)


def judge(expected, first, second, words):
    """(表に書く結果, 照合の判定) を返す。"""
    if isinstance(first, str):
        return "計算できない: " + first[:200], "計算できない"
    if first is None:
        return NONE, "一致" if expected == NONE else "不一致"
    shown = show(first, words)
    if second is not None:
        return shown + "（ほかにも結果がある）", "結果が2つ以上ある"
    return shown, "一致" if expected != NONE and matches(expected, first) else "不一致"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) != 2:
        sys.exit("使い方: python check_examples.py <例のファイル.zin>")
    spec, examples, words = read_examples(Path(sys.argv[1]))
    output, errors = java("zedtypecheck", spec.name, folder=spec.parent)
    mistakes = [line for line in (output + errors).splitlines() if "ERROR" in line]
    if mistakes or "Summary information" not in output + errors:
        print("型検査: 誤りがある。例の計算はしていない。")
        print("\n".join(mistakes) or (output + errors)[-1000:])
        return 1
    print("型検査: 誤りなし\n")
    lines = [f"load {spec.name}"]
    for example in examples:
        lines += [example[2], "next"]
    output, _ = java("zlive", text="\n".join(lines) + "\nquit\n", folder=spec.parent)
    answers = re.split(r"^\w+> ", output, flags=re.M)[2:]
    if len(answers) < 2 * len(examples):
        print("ZLive が、すべての例を計算する前に終了した。\n" + output[-1000:])
        return 1
    print("| 番号 | 例 | 期待する結果 | ZLive が計算した結果 | 照合 |\n|---|---|---|---|---|")
    agreed = 0
    for index, (title, expected, _) in enumerate(examples):
        first, second = map(read_answer, answers[2 * index:2 * index + 2])
        result, verdict = judge(expected, first, second, words)
        agreed += verdict == "一致"
        print(f"| {index + 1} | {title} | {show_expected(expected, words)} | {result} | {verdict} |")
    print(f"\n{len(examples)}件のうち、{agreed}件が一致した。")
    return 0 if agreed == len(examples) else 1


if __name__ == "__main__":
    sys.exit(main())
