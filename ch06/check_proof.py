"""Dafny の証明が、意味のある成功かどうかを調べて、結果を表にする。

使い方: python check_proof.py [Dafny のファイル]    省略すると、conditions.md に書かれたファイルを調べる
環境変数: DAFNY（Dafny.exe の場所。PATH にあれば省略できる）
結果は、画面に表示し、同じ内容を、調べたファイルと同じフォルダの result.md に書く。

同じフォルダに置く物（計算が pay.dfy の Pay のとき）:
    conditions.md     計算、条件、期待する結果の例、わざと入れる誤りを書き、人が確認したファイル
    pay.dfy           計算と条件を書いた Dafny のファイル
    wrong/1.dfy など  「誤り1」などを入れた計算。計算だけを取り出して使う
    approved/pay.dfy  人が条件を確認した後に、pay.dfy をコピーしたファイル

調べることができるのは、function、predicate、lemma だけを並べたファイルである。
読み取ることができない書き方と、Dafny の成功以外の表示は、どれも「確認が必要」とする。
確認が必要な所が1つも無いときだけ、終了コード 0 を返す。
"""

import difflib
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

SKIPS = {"assume": r"\bassume\b", "expect": r"\bexpect\b", "{:...} の指定": r"\{\s*:", "@ の指定": "@"}
UNREADABLE = {"/* */ のコメント": r"/\*|\*/", "文字列か文字": r"\"|(?<!\w)'"}


class CannotCheck(Exception):
    """調べることができない理由を、人に知らせるための例外。"""


@dataclass
class Spec:
    """Dafny のファイルから読み取った内容。"""

    path: Path
    text: str
    function: str
    start: int = -1  # 証明する関数の宣言が始まる位置
    body: slice = field(default_factory=lambda: slice(0, 0))
    head: str = ""  # 入力、型、条件。空白とコメントの違いを除いた物
    signature: str = ""  # 入力と型
    limits: list = field(default_factory=list)  # (行, requires の条件)
    ensures: list = field(default_factory=list)  # (始まりの行, 終わりの行, 条件の番号の一覧, 式)
    others: dict = field(default_factory=dict)  # 条件の式から呼び出せる関数の、名前と本体
    skips: list = field(default_factory=list)
    unreadable: list = field(default_factory=list)


@dataclass
class Conditions:
    file: str
    function: str
    head: list
    examples: list  # (入力の値, 結果, 表の行)
    conditions: dict
    mistakes: dict


# ---- conditions.md を読む部分 ----


def section(text, title):
    part = re.search(rf"^#+\s*{title}.*?$(.*?)(?=^#|\Z)", text, re.M | re.S)
    return part[1] if part else ""


def literal(cell):
    """例の表の値を読み取り、(Dafny に書く値, 単位) を返す。読み取ることができなければ None を返す。"""
    value = re.sub(r"[,、\s]", "", cell)
    if value in ("はい", "いいえ"):
        return ("true" if value == "はい" else "false"), ""
    if value in ("true", "false"):
        return value, ""
    number = re.fullmatch(r"(-?\d+(?:\.\d+)?)([^\d.]*)", value)
    # 「3万円」「2割」「3以上」のように、数だけを取り出すと意味が変わる物は読み取らない
    if not number or re.search(r"[十百千万億兆割分厘半約以未超]", number[2]):
        return None
    return number[1], number[2]


def read_examples(rows):
    examples, units = [], {}
    for row in rows[2:]:
        shown = "| " + " | ".join(row) + " |"
        if "" in row:
            raise CannotCheck(f"conditions.md の「期待する結果の例」に空欄がある: {shown} "
                              "結果は、人が要求仕様書から計算して書く")
        values = []
        for number, cell in enumerate(row):
            if not (read := literal(cell)):
                raise CannotCheck(f"conditions.md の「期待する結果の例」に、読み取ることができない値「{cell}」がある: "
                                  f"{shown} 数か、「はい」「いいえ」で書く")
            if read[1] and units.setdefault(number, read[1]) != read[1]:
                raise CannotCheck(f"conditions.md の「期待する結果の例」の同じ列に、違う単位「{units[number]}」と"
                                  f"「{read[1]}」がある: {shown} 1つの列の単位をそろえる")
            values.append(read[0])
        examples.append((values[:-1], values[-1], row))
    return examples


def read_conditions(path):
    if not path.is_file():
        raise CannotCheck("conditions.md が無い")
    text = path.read_text(encoding="utf-8-sig")
    target = re.search(r"(\w+\.dfy)\s*の\s*(\w+)\s*\(", text)
    if not target:
        raise CannotCheck("conditions.md に「pay.dfy の Pay(total, coupon)」のような、証明する計算の行が無い")
    conditions = dict(re.findall(r"^\s*[-*]\s*(条件\d+)\s*[:：]\s*(.+)$", section(text, "結果が満たすべき条件"), re.M))
    if not conditions:
        raise CannotCheck("conditions.md の「結果が満たすべき条件」に、「- 条件1: 」で始まる条件が無い")
    rows = [[c.strip() for c in line.strip().strip("|").split("|")]
            for line in section(text, "期待する結果の例").splitlines() if line.strip().startswith("|")]
    if len(rows) < 3:
        raise CannotCheck("conditions.md の「期待する結果の例」に、例の表が無い")
    # 「無し」だけだと確かめることができないときは、質問が残っていると見なす
    left = [line.strip() for line in section(text, "要求仕様書から決まらないこと").splitlines() if line.strip()]
    if len(left) != 1 or not re.fullmatch(r"(?:[-*]\s*)?無し。?", left[0]):
        shown = "、".join(f"「{line[:40]}」" for line in left) or "何も書かれていないか、この見出しが無い"
        raise CannotCheck("conditions.md の「要求仕様書から決まらないこと」が「- 無し」だけになっていないので、"
                          f"答えの出ていない質問が残っているおそれがある: {shown}")
    if waiting := [line.strip() for line in text.splitlines() if re.search(r"答えを待つ", line)]:
        raise CannotCheck("conditions.md に、質問の答えを待っている所が残っている: "
                          + "、".join(f"「{line[:60]}」" for line in waiting))
    examples = read_examples(rows)
    mistakes = dict(re.findall(r"^\s*[-*]\s*誤り(\d+)\s*[:：]\s*(.+)$", section(text, "わざと入れる誤り"), re.M))
    return Conditions(target[1], target[2], rows[0], examples, conditions, mistakes)


# ---- Dafny のファイルを読む部分 ----


def flat(text):
    return " ".join(text.split())


def balanced(text):
    """{ と } が対応しているかを調べる。途中で } が多くなれば、計算の外の記述が混ざっている。"""
    depth = 0
    for letter in text:
        depth += (letter == "{") - (letter == "}")
        if depth < 0:
            return False
    return depth == 0


def read_spec(path, function):
    """宣言を1つずつ読み取る。決まった形に当てはまらない行は、すべて unreadable に入れる。"""
    text = path.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    spec = Spec(path, text, function)
    clean = re.sub(r"//[^\n]*", lambda m: " " * len(m[0]), text)  # 位置を変えずにコメントを消す
    for number, line in enumerate(clean.split("\n"), 1):
        spec.skips += [(number, name) for name, pattern in SKIPS.items() if re.search(pattern, line)]
        spec.unreadable += [(number, name) for name, pattern in UNREADABLE.items() if re.search(pattern, line)]
    if any("コメント" in name for _, name in spec.unreadable):
        return spec
    position, lines = 0, []
    for line in clean.split("\n"):
        lines.append((position, line))
        position += len(line) + 1
    index = 0
    while index < len(lines):
        number, (start, line) = index + 1, lines[index]
        index += 1
        if not line.strip():
            continue
        opening = re.match(r"(?:(?:ghost|opaque)\s+)*(function|predicate|lemma)\s+([\w'?]+)", line)
        if not opening:
            spec.unreadable.append((number, f"「{line.split()[0]}」で始まる行"))
            continue
        while index < len(lines) and lines[index][1].rstrip() != "{" and (
                not lines[index][1].strip() or lines[index][1][0].isspace()):
            index += 1
        if index == len(lines) or lines[index][1].rstrip() != "{":
            spec.skips.append((number, f"{opening[2]} の証明か計算が無い宣言（または、{{ と }} の位置の誤り）"))
            continue
        head_end, body_start = lines[index][0], lines[index][0] + len(lines[index][1]) + 1
        index += 1
        while index < len(lines) and lines[index][1].rstrip() != "}":
            index += 1
        if index == len(lines):
            spec.unreadable.append((number, f"{opening[2]} の終わりの }} が無い"))
            break
        body_end = lines[index][0]
        index += 1
        head = clean[start:head_end]
        if not all(balanced(part) for part in (head, clean[body_start:body_end])):
            spec.unreadable.append((number, f"{opening[2]} の {{ と }} の数"))
        if opening[2] == function and opening[1] == "function":
            spec.start = start + line.index("function")
            spec.body = slice(body_start, body_end)
            spec.head = flat(head)
            read_clauses(spec, start, head)
        elif opening[1] != "lemma":
            spec.others[opening[2]] = flat(clean[start:body_end])
    return spec


def read_clauses(spec, start, head):
    """関数の宣言を、型の部分と、requires や ensures の条件に分ける。"""
    marks = [*re.finditer(r"\b(requires|ensures|reads|decreases)\b", head)]
    spec.signature = head[:marks[0].start()] if marks else head
    for mark, after in zip(marks, [*(m.start() for m in marks[1:]), len(head)], strict=True):
        first = spec.text.count("\n", 0, start + mark.start()) + 1
        formula = flat(head[mark.end():after])
        last = first + head[mark.start():after].rstrip().count("\n")
        if mark[1] == "requires":
            spec.limits.append((first, formula))
        elif mark[1] == "ensures":
            # 番号のコメントは、条件が書かれた行の終わりにある
            until = spec.text.find("\n", start + mark.start() + len(head[mark.start():after].rstrip()))
            raw = spec.text[start + mark.start():until]
            spec.ensures.append((first, last, re.findall(r"//.*?(条件\d+)", raw), formula))


def with_mark(spec, body=None, opaque=False, ensures=True):
    """計算を入れ替えるか、隠すか、結果の条件を外した写しを作る。"""
    head = spec.text[spec.start:spec.body.start]
    if not ensures:
        head = flat(spec.signature)
        head = head[head.index("function"):] + "".join(f"\n  requires {rule}" for _, rule in spec.limits) + "\n{\n"
    body = spec.text[spec.body] if body is None else body
    return spec.text[:spec.start] + ("opaque " if opaque else "") + head + body + spec.text[spec.body.stop:]


def changed(old, new):
    """条件か、条件が使う関数が変わっていれば、その名前の一覧を返す。"""
    names = [f"{old.function} の条件"] if old.head != new.head else []
    return names + [name for name, part in old.others.items() if new.others.get(name) != part]


# ---- Dafny を実行する部分 ----


@dataclass
class Result:
    code: int
    output: str
    good: int = 0
    bad: int = 0
    other: str = ""  # 時間切れなど、成功でも失敗でもない表示
    finished: bool = False
    errors: list = field(default_factory=list)  # [行, 説明, 関係する行の一覧]
    contradictory: list = field(default_factory=list)
    warnings: list = field(default_factory=list)

    @property
    def proved(self):
        """検証が最後まで終わり、証明できない所も、時間切れなどの表示も無い。"""
        return self.finished and self.good > 0 and not (self.bad or self.other or self.errors)


def dafny(command, path, *options):
    program = os.environ.get("DAFNY", "dafny")
    try:
        done = subprocess.run([program, command, *options, str(path)], capture_output=True, encoding="utf-8",
                              errors="replace", timeout=600)
    except FileNotFoundError:
        raise CannotCheck("Dafny が見つからない。環境変数 DAFNY に Dafny.exe の場所を設定する") from None
    except subprocess.TimeoutExpired:
        raise CannotCheck("Dafny が10分以内に終わらなかったので、停止した") from None
    return done.returncode, done.stdout + done.stderr


def verify(path):
    code, output = dafny("verify", path, "--warn-contradictory-assumptions", "--show-snippets", "false")
    result = Result(code, output)
    if done := re.search(r"^Dafny program verifier finished with (\d+) verified, (\d+) errors?(.*)$", output, re.M):
        result.finished = "errors detected in" not in output
        result.good, result.bad, result.other = int(done[1]), int(done[2]), done[3].strip(" ,")
    for line in output.splitlines():
        if not (place := re.match(r".*?\((\d+),\d+\): (Error|Warning|Related location)\b:? ?(.*)", line)):
            continue
        number = int(place[1])
        if place[2] == "Error":
            result.errors.append([number, place[3], []])
        elif place[2] == "Related location":
            if result.errors:
                result.errors[-1][2].append(number)
        elif "proved using contradictory assumptions" in place[3]:
            result.contradictory.append(number)
        else:
            result.warnings.append((number, place[3]))
    return result


def verify_text(name, text):
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / name
        copy.write_text(text, encoding="utf-8", newline="\n")
        return verify(copy)


def audit(path):
    """dafny audit が挙げた、証明せずに正しいと見なしている所の行を返す。"""
    code, output = dafny("audit", path)
    done = re.search(r"Dafny auditor completed with (\d+) findings", output)
    lines = sorted({int(n) for n in re.findall(r"\((\d+),\d+\): (?:Warning|Error)", output)})
    if done and code == 0 and int(done[1]) == 0 and not lines:
        return []
    return [(number, "dafny audit が挙げた所") for number in lines] or [(0, "dafny audit が成功しなかった")]


# ---- 調べる部分 ----


def try_examples(spec, examples, hide):
    """条件だけ（hide）か、計算だけから、例の結果が期待どおりに決まるかを調べる。"""
    text = with_mark(spec, opaque=True) if hide else with_mark(spec, ensures=False)
    text = text.rstrip() + "\n"
    first = text.count("\n") + 1
    for index, (inputs, wanted, _) in enumerate(examples):
        call = f"{spec.function}({', '.join(inputs)})"
        text += f"lemma CheckInput{index}() {{ ghost var r := {call}; }}\n"
        text += f"lemma CheckSame{index}() {{ assert {call} == {wanted}; }}\n"
        text += f"lemma CheckOther{index}() {{ assert {call} != {wanted}; }}\n"
    result = verify_text(spec.path.name, text)
    # 時間切れの所も、行の番号が表示されていれば、証明できなかった所として数える
    unproved = result.bad + sum(int(n) for n in re.findall(r"\d+", result.other))
    if not result.finished or unproved > len(result.errors):
        return ["調べることができない"] * len(examples)
    failed = {number for number, _, _ in result.errors}
    verdicts = []
    for index in range(len(examples)):
        entry, same, other = (first + 3 * index + k in failed for k in range(3))
        if entry:
            verdicts.append("入力の条件を満たさないので、証明の対象に入っていない")
        elif not same:
            verdicts.append("一致" if other else "結果の条件どうしが矛盾している" if hide else "調べることができない")
        elif hide:
            verdicts.append("条件だけでは、結果が決まらない" if other else "条件が、違う結果を求めている")
        else:
            verdicts.append("違う結果になる" if not other else "調べることができない")
    return verdicts


def table(head, rows):
    lines = ["| " + " | ".join(str(cell).replace("|", "¦") for cell in row) + " |" for row in [head, *rows]]
    return [lines[0], "|" + "---|" * len(head), *lines[1:], ""]


def describe(spec, number, conditions):
    """行の番号から、conditions.md の条件の番号と文を返す。"""
    for first, last, names, formula in spec.ensures:
        if first <= number <= last:
            known = [f"{name}「{conditions[name]}」" for name in names if name in conditions]
            return "、".join(known) or f"番号の無い条件 `{formula}`"
    return ""


def explain_errors(spec, result, conditions):
    lines = ["証明できなかった所は、次のとおりである。", ""]
    source = spec.text.split("\n")
    seen = []
    for number, message, related in result.errors:
        names = [text for n in [*related, number] if (text := describe(spec, n, conditions))]
        shown = f"証明できなかった条件: {names[0]}" if names else (
            f"`{source[number - 1].strip()}`（Dafny の表示: {message}）")
        if (item := f"- {number}行目。{shown}") not in seen:
            seen.append(item)
    return [*lines, *(seen or ["- Dafny が、場所を示していない"]), ""]


def try_mistakes(spec, mistakes):
    """調べるファイルの計算だけを、誤りを入れた計算に置き換えて、結果の条件に違反するかを調べる。"""
    rows, problems, changes, found = [], [], [], 0
    original = [line.strip() for line in spec.text[spec.body].splitlines() if line.strip()]
    for number, mistake in mistakes.items():
        path = spec.path.parent / "wrong" / f"{number}.dfy"
        verdict, wrong = f"wrong/{number}.dfy が無い", None
        if path.is_file():
            wrong = read_spec(path, spec.function)
            verdict = "読み取ることができない" if wrong.start < 0 or wrong.unreadable or wrong.skips else ""
        if wrong and not verdict:
            body = wrong.text[wrong.body]
            lines = [line.strip() for line in body.splitlines() if line.strip()]
            shown = [line for line in difflib.ndiff(original, lines) if line[0] in "+-"]
            shown_lines = ["```", *shown, "```"] if shown else ["変わった行は無い。"]
            changes += [f"誤り{number}: {mistake}", "", *shown_lines, ""]
            result = verify_text(spec.path.name, with_mark(spec, body=body))
            about = [e for e in result.errors if re.search("postcondition|subset constraints", e[1])]
            if not shown:
                verdict = "今の計算と同じである"
            elif not result.finished:
                verdict = "書き方の誤りがあり、検証できない"
            elif about and len(about) == len(result.errors):
                verdict = "証明に失敗したので、誤りが見つかった"
                found += 1
            elif result.proved and not result.warnings:
                verdict = "証明に成功したので、誤りが見つからなかった"
            else:
                verdict = "条件の違反とは別の理由で、証明に成功しなかった"
        rows.append([f"誤り{number}: {mistake}", verdict])
        if "見つかった" not in verdict:
            problems.append(f"誤り{number}が「{verdict}」である")
    lines = table(["計算に入れた誤り", "結果"], rows)
    lines += [f"誤り{len(mistakes)}個のうち、{found}個が見つかった。", ""]
    if changes:
        lines += ["変えた行は、次のとおりである。- が元の計算、+ が誤りを入れた計算である。", "", *changes]
    return lines, problems


def examine(path, asked):
    spec = read_spec(path, asked.function)
    result = verify(path)
    lines, problems = [f"# {path.name} の証明の確認", "", "## 1. 証明", ""], []
    if not result.finished:
        output = "\n".join(line for line in result.output.splitlines() if "Error" in line) or result.output
        lines += ["書き方の誤りがあり、検証できない。", "", "```", output.strip()[:2000], "```", ""]
        return lines, ["書き方の誤りがある"]
    skips = sorted(dict(sorted([*audit(path), *spec.skips], reverse=True)).items())  # 1行に1つだけ表示する
    limits = "、".join(f"{number}行目 `{rule}`" for number, rule in spec.limits)
    proof = f"証明に成功した関数など {result.good}個、証明できない所 {result.bad}か所"
    proof += f"、ほかの表示 {result.other}" if result.other else "、時間切れなど 無し"
    contradiction = "無し"
    if result.contradictory:
        contradiction = "ある。原因の候補は、入力を制限する条件の " + (limits or "ほかの、証明の途中の記述")
        problems.append("矛盾した条件を使った証明がある")
    approved = path.parent / "approved" / path.name
    condition = "まだ approved フォルダに、確認した記述が無い"
    if approved.is_file():
        old = read_spec(approved, asked.function)
        names = changed(old, spec) if old.start >= 0 and not old.unreadable else ["approved の記述を読み取ることができない"]
        condition = "変わっている: " + "、".join(names) if names else "変わっていない"
        problems += ["人が確認した後に、条件が変わっている。conditions.md と合っていれば、人がもう一度確認し、"
                     "approved フォルダの記述を置き換える"] if names else []
    numbered = {name for _, _, names, _ in spec.ensures for name in names}
    missing = [name for name in asked.conditions if name not in numbered]
    missing += [f"{first}行目の条件" for first, _, names, _ in spec.ensures if not set(names) & set(asked.conditions)]
    lines += table(["調べたこと", "結果"], [
        ["計算が条件を満たすことの証明", proof],
        ["証明を飛ばす書き方", "、".join(f"{n}行目の {name}" if n else name for n, name in skips) or "無し"],
        ["矛盾した条件を使った証明", contradiction],
        ["型のほかに、入力を制限する条件", limits + "（conditions.md と照合する）" if limits else "無し"],
        ["conditions.md と Dafny の記述で、番号が対応しない条件", "、".join(missing) or "無し"],
        ["人が確認した後の、条件の変更", condition],
        ["読み取ることができない書き方",
         "、".join(f"{n}行目の {name}" for n, name in dict(spec.unreadable).items()) or "無し"]])
    if not result.proved:
        lines += explain_errors(spec, result, asked.conditions)
        problems.append("証明に成功していない")
    if skips:
        problems.append("証明を飛ばす書き方がある")
    if missing:
        problems.append("conditions.md と Dafny の記述で、番号が対応しない条件がある")
    if result.warnings:
        lines += ["Dafny の警告は、次のとおりである。", "", *(f"- {n}行目: {text}" for n, text in result.warnings), ""]
        problems.append("Dafny の警告がある")
    if result.proved and result.code != 0 and not (result.warnings or result.contradictory):
        problems.append(f"Dafny が、成功ではない終了コード {result.code} を返した")
    if spec.unreadable or spec.start < 0:
        problems.append("読み取ることができない書き方があるので、残りを調べていない" if spec.unreadable
                        else f"計算 {spec.function} を読み取ることができない")
        return lines, problems

    rules, sums = (try_examples(spec, asked.examples, hide) for hide in (True, False))
    lines += ["## 2. 期待する結果の例", ""]
    lines += table([*asked.head, "条件だけから求めた結果", "計算した結果"],
                   [[*row, *pair] for (_, _, row), *pair in zip(asked.examples, rules, sums, strict=True)])
    for name, verdicts in (("条件だけから求めた結果", rules), ("計算した結果", sums)):
        agreed = verdicts.count("一致")
        lines.append(f"{name}は、{len(verdicts)}件のうち、{agreed}件が一致した。\n")
        if agreed < len(verdicts):
            problems.append(f"{name}が一致しない例がある")

    lines += ["## 3. わざと誤りを入れた計算の証明", ""]
    if not result.proved or skips:
        return [*lines, "1 に確認が必要な所があるので、調べていない。", ""], problems
    if not asked.mistakes:
        lines += ["conditions.md に「- 誤り1: 」で始まる誤りが無い。", ""]
        return lines, [*problems, "わざと誤りを入れた計算で、証明に失敗することを確認していない"]
    shown, more = try_mistakes(spec, asked.mistakes)
    return lines + shown, problems + more


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) > 2:
        sys.exit("使い方: python check_proof.py [Dafny のファイル]")
    given = Path(sys.argv[1]).resolve() if len(sys.argv) == 2 else None
    folder = given.parent if given else Path.cwd()
    try:
        asked = read_conditions(folder / "conditions.md")
        path = given or folder / asked.file
        if not path.is_file():
            raise CannotCheck(f"{path.name} が無い")
        lines, problems = examine(path, asked)
    except CannotCheck as reason:
        lines, problems = ["# 証明の確認", "", "調べることができなかった。", ""], [str(reason)]
    lines += ["## まとめ", "", *(f"- 確認が必要: {problem}" for problem in problems)]
    if not problems:
        lines.append("- 確認が必要な所は無い。")
    text = "\n".join(lines) + "\n"
    print(text)
    (folder / "result.md").write_text(text, encoding="utf-8", newline="\n")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
