r"""TLA+ のモデルを TLC で調べ、結果と反例を日本語の表で表示する。

使い方: python check_model.py <検査のファイル.txt>
環境変数: TLA2TOOLS_JAR（tla2tools.jar の場所）、JAVA_EXE（java の場所。PATH にあれば省略できる）

検査のファイルには、次の形の行を書く。

    # 設計: design.md
    # 条件: NoOverbooking = 予約した人数は定員を超えない
    # 操作: Check = 残席を確認する
    # 言葉: state = 申し込みの進み具合
    # 言葉: checked = 確認済み
    # 言葉: 1番 = 申し込みA
    check 調べる設計 Design.tla NumGuests=2 Seats=1
    check わざと誤った設計 DesignWrong.tla NumGuests=2 Seats=1
    check 厳しくした条件 DesignStrict.tla NumGuests=2 Seats=1

「設計」は、モデルのもとにした設計のファイルである。その「設計者に決めてほしいこと」が「- 無し」だけに
なっていなければ、答えの出ていない質問が残っていると見なし、合格にしない。
「質問のほかに、書かれていないこと」に仮の扱いがあれば、その件数を表示する。合格にするかどうかには影響しない。
「調べる設計」は必ず書く。「わざと誤った設計」と「厳しくした条件」は、違反が見つかるはずの検査で、
モデルが違反を見つけることができるかを確認するために書く。
「条件」は TLC に調べさせる条件、「操作」はモデルに書いた操作の名前である。
「言葉」は、値の名前や、申し込みなどの番号の代わりに表に表示する言葉である。
check の行の最後には、モデルの CONSTANTS に与える値を書く。設定ファイルはこのプログラムが作る。
どの検査にも見直す所が無く、答えが決まっていない質問も無いときだけ、終了コード 0 を返す。
"""

import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

DESIGN, WRONG, STRICT = "調べる設計", "わざと誤った設計", "厳しくした条件"
SECONDS = 300


def read_checks(path):
    """({"条件": {名前: 言葉}, "操作": …, "言葉": …}, [(種類, モデル, {定数: 値})], 設計のファイル) を返す。"""
    words, checks, design = {"条件": {}, "操作": {}, "言葉": {}}, [], None
    for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        line = line.strip()
        if match := re.match(r"#\s*(条件|操作|言葉)\s*[:：]\s*(\S+)\s*=\s*(.+)", line):
            words[match[1]][match[2]] = match[3]
        elif match := re.match(r"#\s*設計\s*[:：]\s*(.+)", line):
            design = path.parent / match[1]
        elif line.startswith("check "):
            kind, model, *values = line.split()[1:] + [""] * max(0, 3 - len(line.split()))
            if kind not in (DESIGN, WRONG, STRICT) or not model.endswith(".tla"):
                sys.exit(f"{number}行目: 「check {DESIGN} <モデル.tla> <名前=値>」の形で書いてください。")
            if not (path.parent / model).is_file():
                sys.exit(f"{number}行目: モデルのファイルがありません: {model}")
            checks.append((kind, path.parent / model, dict(v.split("=", 1) for v in values if "=" in v)))
        elif line and not line.startswith("#"):
            sys.exit(f"{number}行目: 読み取ることができない行です: {line}")
    if not (words["条件"] and words["操作"] and checks):
        sys.exit("「# 条件:」「# 操作:」「check」の行を、それぞれ1つ以上書いてください。")
    if not design or not design.is_file():
        sys.exit("「# 設計: design.md」の形で、モデルのもとにした設計のファイルを書いてください。")
    known = set().union(*(definitions(model) for _, model, _ in checks))
    if unknown := [name for name in [*words["条件"], *words["操作"]] if name not in known]:
        sys.exit(f"どのモデルにも書かれていない名前です: {'、'.join(unknown)}")
    return words, checks, design


def section(design, title):
    """設計のファイルの、title の見出しの下に書かれている行を返す。見出しが無ければ None を返す。"""
    left, level = [], 0
    for line in design.read_text(encoding="utf-8-sig").splitlines():
        heading = re.match(r"(#+)\s*(.*?)\s*#*$", line)
        if heading and heading[2] == title:
            level = len(heading[1])
        elif heading and level and len(heading[1]) <= level:
            level = -1  # この見出しの項が終わった
        elif level > 0 and line.strip():
            left.append(line.rstrip())
    return left if level else None


def is_none(lines):
    """「無し」の1行だけが書かれているかを返す。"""
    return len(lines) == 1 and bool(re.fullmatch(r"(?:[-*]\s*)?無し。?", lines[0].strip()))


def open_questions(design):
    """「設計者に決めてほしいこと」に、「無し」のほかに書かれている行を返す。

    「無し」の1行だけだと確かめることができないときは、質問が残っていると見なす。
    """
    left = section(design, "設計者に決めてほしいこと")
    if left is None:
        return ["「設計者に決めてほしいこと」という見出しが無い"]
    if is_none(left):
        return []
    return [line.strip() for line in left] or ["見出しの下に何も書かれていない"]


def assumptions(design):
    """AI が仮に決めた扱いが残っていることを知らせる文を返す。無ければ空の文を返す。"""
    left = section(design, "質問のほかに、書かれていないこと")
    if left is None:
        return f"{design.name} に「質問のほかに、書かれていないこと」という見出しが無い"
    if not left or is_none(left):
        return ""
    count = sum(bool(re.match(r"[-*] |\d+\. ", line)) for line in left) or len(left)
    return f"{design.name} に、AI が仮に決めた扱いが{count}件書かれている。設計者の考えと合っているかを確認する"


def run_tlc(model, conditions, constants):
    """TLC の表示を返す。時間内に終わらなければ None を返す。"""
    jar = os.environ.get("TLA2TOOLS_JAR")
    if not jar or not Path(jar).is_file():
        sys.exit("tla2tools.jar が見つかりません。環境変数 TLA2TOOLS_JAR に場所を設定してください。")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        config = Path(folder, "model.cfg")
        lines = ["INIT Init", "NEXT Next", *(f"INVARIANT {name}" for name in conditions)]
        lines += ["CONSTANTS"] * bool(constants) + [f"  {n} = {v}" for n, v in constants.items()]
        config.write_text("\n".join(lines) + "\n", encoding="utf-8")
        command = [os.environ.get("JAVA_EXE", "java"), "-Duser.language=en", "-XX:+UseParallelGC",
                   "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-Dstderr.encoding=UTF-8",
                   "-cp", str(Path(jar).resolve()), "tlc2.TLC", "-deadlock", "-coverage", "1",
                   "-metadir", folder, "-config", str(config), model.name]
        try:
            done = subprocess.run(command, cwd=model.parent, capture_output=True,
                                  encoding="utf-8", errors="replace", timeout=SECONDS)
        except FileNotFoundError:
            sys.exit("java が見つかりません。環境変数 JAVA_EXE に場所を設定してください。")
        except subprocess.TimeoutExpired:
            return None
    return done.stdout + done.stderr


def split(text, mark):
    """かっこの中の区切りを除いて、mark で分ける。"""
    parts, depth, start, index = [], 0, 0, 0
    while index < len(text):
        two = text[index:index + 2]
        if depth == 0 and text.startswith(mark, index):
            parts.append(text[start:index])
            index = start = index + len(mark)
            continue
        step = 2 if two in ("<<", ">>") else 1
        depth += (two == "<<" or text[index] in "[({") - (two == ">>" or text[index] in "])}")
        index += step
    return [part.strip() for part in [*parts, text[start:]]]


def read_value(text):
    """申し込みごとの値のような対応は {番号か名前: 値} に、ほかの値は {"": 値} にする。"""
    text = " ".join(text.split())
    if text.startswith("<<") and text != "<<>>":
        return {f"{i}番": v for i, v in enumerate(split(text[2:-2], ","), 1)}
    if text.startswith("[") and "|->" in text:
        return dict(split(item, "|->") for item in split(text[1:-1], ","))
    if text.startswith("(") and ":>" in text:
        pairs = (split(item, ":>") for item in split(text[1:-1], "@@"))
        return {f"{k}番" if k.isdigit() else k.strip('"'): v for k, v in pairs}
    return {"": text}


def read_trace(output):
    """[(操作の名前, {変数: 値の辞書})] を返す。"""
    trace = []
    pattern = r"^State \d+: <(\w+|Initial predicate)[^\n]*>\n(.*?)(?=\n\n|\Z)"
    for name, body in re.findall(pattern, output, flags=re.M | re.S):
        items = re.split(r"^/\\ ", body, flags=re.M)
        pairs = (item.split(" = ", 1) for item in items if " = " in item)
        trace.append((name, {variable.strip(): read_value(value) for variable, value in pairs}))
    return trace


def show_trace(trace, words):
    names = words["言葉"]

    def word(value):
        return names.get(value) or re.sub(r'"([^"]*)"', lambda m: names.get(m[1], m[1]), value)

    print("| 順番 | 行われた操作 | 変わった値 |\n|---|---|---|")
    before = None
    for index, (action, state) in enumerate(trace):
        cells = []
        for variable, values in state.items():
            for key, value in values.items():
                old = before and before.get(variable, {}).get(key)
                if value != old:
                    change = f"{word(old)} → {word(value)}" if old else word(value)
                    owner = f"{word(key)}の" if key else ""
                    cells.append(f"{owner}{names.get(variable, variable)}: {change}")
        title = words["操作"].get(action, action) if index else "無し"
        print(f"| {index or '最初'} | {title} | {'、'.join(cells) or '無し'} |")
        before = state


def definitions(path):
    """{名前: 定義の式} を返す。コメントは除く。"""
    text = re.sub(r"\\\*.*", "", path.read_text(encoding="utf-8-sig"))
    text = re.sub(r"\(\*.*?\*\)", "", text, flags=re.S)
    found = {}
    pattern = r"^(\w+)(?:\([^)\n]*\))?\s*==(.*?)(?=^\w[\w(), ]*==|^(?:CONSTANT|VARIABLE|ASSUME|THEOREM)|^====|\Z)"
    for name, body in re.findall(pattern, text, flags=re.M | re.S):
        found[name] = " ".join(body.split())
    return found


def condition_text(path, condition):
    """条件の式と、その式が使う定義を、すべて返す。"""
    found, result, waiting = definitions(path), {}, [condition]
    while waiting:
        name = waiting.pop()
        if name in found and name not in result:
            result[name] = found[name]
            waiting += re.findall(r"\w+", found[name])
    return result


def judge(kind, model, output, words):
    """(TLC の結果, 見つかった状態の数, {操作: 実行された回数}, 判定) を返す。"""
    if output is None:
        return f"{SECONDS}秒では終わらなかった", "", {}, "範囲を狭くする"
    found = re.findall(r"([\d,]+) distinct states found", output)
    states = found[-1] if found else ""
    if re.search(r"Invariant \w+ is violated by the initial state", output):
        return "最初の状態が条件に違反した", states, {}, "最初の状態を修正する"
    if re.search(r"Invariant \w+ is violated", output):
        return "違反が見つかった", states, {}, "反例を確認する" if kind == DESIGN else "期待どおり"
    if "No error has been found" not in output:
        return "調べることができなかった", states, {}, "モデルを修正する"
    written = definitions(model)
    counts = {name: 0 for name in words["操作"] if name in written}
    # 長い検査では途中の回数も表示されるので、最後の表示だけを使う。操作の中の分岐の回数は合計する。
    last = output.rpartition("The coverage statistics at")[2]
    for name, times in re.findall(r"^<(\w+) line [^>]*>: \d+:(\d+)", last, flags=re.M):
        if name != "Init":
            counts[name] = counts.get(name, 0) + int(times)
    if kind != DESIGN:
        return "違反が見つからなかった", states, counts, "モデルか範囲を修正する"
    verdict = "モデルか範囲を修正する" if 0 in counts.values() else "見直す所は無い"
    return "違反が見つからなかった", states, counts, verdict


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) != 2:
        sys.exit("使い方: python check_model.py <検査のファイル.txt>")
    words, checks, design = read_checks(Path(sys.argv[1]))
    questions = open_questions(design)
    for name, title in words["条件"].items():
        print(f"調べた条件: {title}（{name}）")
    print("\n| 番号 | モデル | 調べた範囲 | TLC の結果 | 調べた状態の数 | 判定 |\n|---|---|---|---|---|---|")
    details, verdicts, traced = [], [], set()
    for index, (kind, model, constants) in enumerate(checks, 1):
        output = run_tlc(model, words["条件"], constants)
        result, states, counts, verdict = judge(kind, model, output, words)
        verdicts.append(verdict)
        area = "、".join(f"{words['言葉'].get(n, n)} {v}" for n, v in constants.items())
        print(f"| {index} | {kind}（{model.name}） | {area or 'モデルに書いた値'} | {result} | {states} | {verdict} |")
        details.append((index, kind, model, counts, output, result))

    if any(counts for _, _, _, counts, _, _ in details):
        print("\n違反が見つからなかった検査で、操作が実行された回数\n\n| 番号 | 操作 | 回数 |\n|---|---|---|")
    for index, _, _, counts, _, _ in details:
        for name, times in counts.items():
            title = words["操作"].get(name, name)
            print(f"| {index} | {title}（{name}） | {times or '0（実行されなかった）'} |")
    for index, kind, model, _, output, result in details:
        if result == "違反が見つかった" and model not in traced:
            traced.add(model)
            broken = re.search(r"Invariant (\w+) is violated", output)[1]
            title = STRICT if kind == STRICT else f"条件「{words['条件'].get(broken, broken)}」"
            print(f"\n番号{index}の{kind}の反例（{title}に違反する順序）\n")
            show_trace(read_trace(output), words)
        elif result == "調べることができなかった":
            place = re.search(r"\*\*\*|^Error:|^Exception|Could not", output, flags=re.M)
            print(f"\n番号{index}のエラー\n\n{output[place.start() if place else 0:][:800]}")

    models = {kind: {m for k, m, _ in checks if k == kind} for kind in (DESIGN, WRONG, STRICT)}
    ok = all(verdict in ("見直す所は無い", "期待どおり") for verdict in verdicts)
    if not models[DESIGN]:
        print(f"\nまとめ: {DESIGN}の検査が無い。「check {DESIGN}」の行が必要である")
        return 1
    if models[WRONG]:
        same = all(len({str(condition_text(m, c)) for m in models[DESIGN] | models[WRONG]}) == 1 for c in words["条件"])
        print("\n条件の式: 2つのモデルで" + ("同じ" if same else "違う。わざと誤った設計のモデルの条件を、調べる設計のモデルと同じ式に修正する必要がある"))
        ok = ok and same
    if models[STRICT]:
        others = [{n: d for n, d in definitions(m).items() if n not in words["条件"]}
                  for m in models[DESIGN] | models[STRICT]]
        same = all(other == others[0] for other in others)
        verdict = "調べる設計のモデルと同じ" if same else "調べる設計のモデルと違う所がある。その所を、調べる設計のモデルと同じ記述に修正する必要がある"
        print(f"\n厳しくした条件のモデル: 条件の式のほかは、{verdict}")
        ok = ok and same
    if questions:
        shown = " ".join(questions)
        print(f"\n設計者への質問: {design.name} の「設計者に決めてほしいこと」が「- 無し」だけになっていないので、"
              f"答えの出ていない質問が残っているおそれがある: {shown[:200] + ('…' if len(shown) > 200 else '')}")
    if notice := assumptions(design):
        print(f"\n仮の扱い: {notice}")
    if not ok:
        summary = "見直す所か、人が確認する反例がある"
    elif not models[WRONG] and not models[STRICT]:
        summary = "違反は見つからなかったが、モデルが違反を見つけることができるかは確認していない"
    elif questions:
        summary = "モデルに見直す所は無いが、設計者への質問が残っている"
    else:
        summary = "どの検査にも、見直す所は無い"
    print("\nまとめ: " + summary)
    return 0 if summary == "どの検査にも、見直す所は無い" else 1


if __name__ == "__main__":
    sys.exit(main())
