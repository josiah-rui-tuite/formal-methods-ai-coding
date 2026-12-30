"""Hypothesis のテストを実行し、違反した入力、実際に試した入力、わざと誤りを入れたコードの結果を表にする。

使い方: python check_tests.py [フォルダ]    省略すると、現在のフォルダを調べる
結果は、画面に表示し、同じ内容を、調べたフォルダの result.md に書く。

調べるフォルダに用意するファイル（関数が pay.py の pay のとき）:
    requirements.md  要求仕様書。conditions.md とわざと誤りを入れた関数の「根拠」の文が、ここにあるかを調べる
    conditions.md  関数、入力の範囲、条件、必ず試す場合、決まった例を書いたファイル。人が確認してから使う
    pay.py         調べる関数。引数と戻り値が整数の関数だけを調べることができる
    test_pay.py    条件ごとのテスト。説明の文字列を「条件1」のように、条件の番号で始める
    wrong/*.py     わざと誤りを入れた関数。先頭に、次の3行を書く
                       # 誤り: クーポンの額を引いていない
                       # 根拠: 「支払額は、合計金額から、この割引の額とクーポンの額を引いた金額とする。」
                       # 例: pay(3000, 500)
まとめに「確認が必要」が1つも無いときだけ、終了コード 0 を返す。
読み取ることができない行や、実行されなかったテストがあるときも、「確認が必要」と表示する。
"""

import ast
import functools
import importlib
import inspect
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PASS, FAIL, ERROR = "違反なし", "違反あり", "実行できない"
INPUTS = 1000  # 1つのテストで試す入力の数。Hypothesis の既定の100個では、範囲の端を試さないことがある

# ---- ここから record の終わりまでは、pytest が読み込んで、テストに渡された入力を記録する部分 ----

records: dict = {}
current: dict = {"case": None}


def pytest_configure(config):
    import hypothesis

    module = importlib.import_module(os.environ["CHECK_MODULE"])
    name = os.environ["CHECK_FUNCTION"]
    function, original_event = getattr(module, name), hypothesis.event

    @functools.wraps(function)
    def call(*args, **kwargs):
        case, shown = current["case"], ", ".join([*map(repr, args), *(f"{k}={v!r}" for k, v in kwargs.items())])
        try:
            answer = function(*args, **kwargs)
        except Exception as error:
            if case is not None:
                case["calls"].append([f"{name}({shown})", f"{type(error).__name__} で停止"])
                case["stopped"] = True
            raise
        if case is not None:
            case["calls"].append([f"{name}({shown})", repr(answer)])
            case["arguments"].append(dict(inspect.signature(function).bind(*args, **kwargs).arguments))
        return answer

    def event(value, payload=""):
        if current["case"] is not None:
            frame = sys._getframe(1)
            names = frame.f_code.co_varnames[:frame.f_code.co_argcount]
            shown = ", ".join(f"{n}={frame.f_locals[n]!r}" for n in names)
            current["case"]["events"].setdefault(str(value), shown)
        original_event(value, payload)

    setattr(module, name, call)
    hypothesis.event = event
    hypothesis.settings.register_profile("check_tests", max_examples=INPUTS, deadline=None)
    hypothesis.settings.load_profile("check_tests")


def pytest_runtest_setup(item):
    test = getattr(item, "obj", None)
    data = records[item.name] = {"doc": inspect.getdoc(test) or "", "inputs": 0, "ranges": {}, "values": {},
                                 "events": {}, "excluded": [], "last": None, "result": PASS, "message": ""}
    handle = getattr(test, "hypothesis", None)
    data["property"] = handle is not None
    if handle is None:
        data["calls"] = []
        current["case"] = {"calls": data["calls"], "arguments": [], "events": {}, "stopped": False}
        return
    inner = handle.inner_test

    @functools.wraps(inner)
    def run(*args, **kwargs):
        case = current["case"] = {"calls": [], "arguments": [], "events": {}, "stopped": False}
        try:
            answer = inner(*args, **kwargs)
        except Exception as error:
            if type(error).__name__ == "UnsatisfiedAssumption":  # assume で除いた入力
                data["excluded"].append(", ".join(f"{k}={v!r}" for k, v in kwargs.items()))
                raise
            data["last"] = {"input": {k: repr(v) for k, v in kwargs.items()}, "calls": case["calls"],
                            "stopped": case["stopped"]}
            raise
        finally:
            current["case"] = None
        record(data, case)
        return answer

    handle.inner_test = run


def pytest_runtest_teardown(item):
    current["case"] = None


def record(data, case):
    """条件が成り立った入力を1つ記録する。assume で除いた入力は、ここに来ないので数えない。"""
    data["inputs"] += 1
    for arguments in case["arguments"]:
        for name, value in arguments.items():
            if isinstance(value, (int, float)) and value == value:
                low, high = data["ranges"].get(name, (value, value))
                data["ranges"][name] = (min(low, value), max(high, value))
                data["values"].setdefault(name, {})[value] = 1
    for name, shown in case["events"].items():
        count, example = data["events"].get(name, (0, shown))
        data["events"][name] = (count + 1, min(example, shown, key=lambda text: (len(text), text)))


def pytest_runtest_makereport(item, call):
    if call.excinfo is None or item.name not in records:
        return
    data, error = records[item.name], call.excinfo.value
    errors = list(getattr(error, "exceptions", [error]))
    stopped = bool(data["last"] and data["last"]["stopped"])
    broken = all(isinstance(e, AssertionError) for e in errors) or stopped
    data["result"] = FAIL if call.when == "call" and broken else ERROR
    data["message"] = f"{type(error).__name__}: {str(error).splitlines()[0] if str(error) else ''}"


def pytest_sessionfinish(session, exitstatus):
    Path(os.environ["CHECK_OUTPUT"]).write_text(json.dumps(records, ensure_ascii=False), encoding="utf-8")


# ---- ここから後は、テストを実行して表を作る部分 ----


NUMBER = r"-?\d[\d,]*(?:\.\d+)?(?![万千億])"
SECTIONS = ("関数", "入力の範囲", "条件", "必ず試す場合", "決まった例", "要求仕様書から決まらないこと")
QUESTIONS = SECTIONS[-1]


def missing_quotes(text, folder):
    """「根拠」の行に写された文のうち、同じフォルダの requirements.md に無い物を返す。

    「合計金額」のような語だけでは根拠にならないので、「。」で終わる文か、1行の全体だけを、文として扱う。
    """
    path = folder / "requirements.md"
    text_lines = path.read_text(encoding="utf-8-sig").splitlines() if path.is_file() else []
    whole = {re.sub(r"\s", "", re.sub(r"^\s*(?:[-*]|\d+[.)．])\s*", "", line)) for line in text_lines}
    source = re.sub(r"\s", "", "".join(text_lines))
    quotes = re.split(r"」\s*、?\s*「", text.strip().removeprefix("「").removesuffix("」"))

    def found(quote):
        quote = re.sub(r"\s", "", quote)
        return quote in whole or (quote.endswith("。") and len(quote) > 1 and quote in source)

    return [quote for quote in quotes if not found(quote)]


def to_number(text):
    text = text.replace(",", "")
    return float(text) if "." in text else int(text)


def read_range(text):
    """「0円から1,000円まで」を (0, 1000)、「0円だけ」を (0, 0) にする。読み取れなければ None を返す。"""
    text = re.sub(r"（[^）]*）", "", text)
    if match := re.fullmatch(rf"({NUMBER})\D*から\s*({NUMBER})\D*まで\D*", text.strip()):
        return to_number(match[1]), to_number(match[2])
    if match := re.fullmatch(rf"({NUMBER})\D*だけ\D*", text.strip()):
        return to_number(match[1]), to_number(match[1])
    return None


def read_conditions(path):
    """conditions.md を読み取る。読み取ることができない行は、plan["problems"] に入れる。"""
    if not path.is_file():
        sys.exit(f"{path.name} がありません。")
    text = path.read_text(encoding="utf-8-sig")
    target = re.search(r"(\w+)\.py\s*の\s*(\w+)\s*\(([^)]*)\)", text)
    if not target:
        sys.exit("conditions.md に「pay.py の pay(total, coupon)」のように、調べる関数を書いてください。")
    parts, title, notes, item, reasons, seen = {}, "", [], "", {}, False
    for line in text.splitlines():
        if heading := re.match(r"(#+)\s*(.+)", line):
            title = heading[2].strip()
            first, seen = not seen, True
            if title not in SECTIONS and not (first and len(heading[1]) == 1):  # 先頭の「# 条件と入力の範囲」は題
                notes.append(f"conditions.md の見出し「{title}」を読み取ることができない")
        elif reason := re.match(r"\s+[-*]\s*根拠\s*[:：]\s*(.*)", line):
            reasons[item] = reasons.get(item, "") + reason[1].strip()
        elif line.strip() and not re.match(r"\s+[-*]\s*見つけることができる誤り\s*[:：]", line):
            parts.setdefault(title, []).append(line)
            if title in ("入力の範囲", "条件") and re.match(r"[-*]", line):
                item = re.match(r"[-*]\s*([^:：]+)", line)[1].strip()
                if item == "決まり":  # 決まりは2つ以上書くことがあるので、文の全体で区別する
                    item = line.strip(" -*")
                reasons.setdefault(item, "")
            if title != QUESTIONS and re.search(r"質問\s*\d|答えを待|未定|未確定|確認中", line):
                notes.append(f"答えが決まっていない質問が残っている（{line.strip(' -*')}）")
    for item, reason in reasons.items():
        if not reason:
            notes.append(f"conditions.md の「{item}」に、根拠の文が無い")
        else:
            notes += [f"conditions.md の「{item}」の根拠の文「{quote}」が、requirements.md に無い"
                      for quote in missing_quotes(reason, path.parent)]
    arguments = [name.strip() for name in target[3].split(",") if name.strip()]
    labels = {}
    for name in arguments:
        if match := re.search(rf"\b{name}\s*は\s*([^、。\s]+)", "\n".join(parts.get("関数", []))):
            labels[match[1]] = name
    plan = {"module": target[1], "function": target[2], "arguments": arguments, "ranges": {}, "rules": [],
            "conditions": {}, "special": {}, "cases": [], "examples": [], "problems": notes}
    problems = plan["problems"]

    def unknown(line):
        problems.append(f"conditions.md の「{line.strip()}」を読み取ることができない")

    def range_line(line, ranges):
        text = re.sub(r"^\s*[-*]\s*(範囲\s*[:：])?", "", line).replace("：", ":")
        for part in re.split(r"、(?=[^、:]+:)", text):  # 「合計金額: …、クーポンの額: …」のように、2つ書かれた行
            name, _, value = part.partition(":")
            found = read_range(value)
            if name.strip() in labels and found:
                ranges[labels[name.strip()]] = found
            else:
                unknown(line)

    for line in parts.get("入力の範囲", []):
        if match := re.match(r"\s*[-*]\s*決まり\s*[:：]\s*(.+)", line):
            plan["rules"].append(match[1])
        else:
            range_line(line, plan["ranges"])
    last = None
    for line in parts.get("条件", []):
        if match := re.match(r"\s*[-*]\s*(条件\d+)\s*(?:（[^）]*）)?\s*[:：]\s*(.+)$", line):
            last = match[1]
            if last in plan["conditions"]:
                problems.append(f"conditions.md に{last}が2つある")
            plan["conditions"][last] = match[2].strip()
        elif last and re.match(r"\s+[-*]\s*範囲\s*[:：]", line):
            range_line(line, plan["special"].setdefault(last, {}))
        else:
            unknown(line)
    for line in parts.get("必ず試す場合", []):
        if match := re.match(r"\s*(?:[-*]|\d+[.)．])\s*(.+)$", line):
            plan["cases"].append(match[1].strip())
        else:
            unknown(line)
    # 「- 無し」だけのときに合格とする。見出しが無いときや、中身が空のときも、合格にしない
    questions = parts.get(QUESTIONS, [])
    if not questions:
        problems.append(f"conditions.md に「{QUESTIONS}」が無いか、「- 無し」と書かれていない")
    elif len(questions) > 1 or not re.fullmatch(r"\s*[-*]?\s*(無し|なし)。?\s*", questions[0]):
        problems += [f"答えが決まっていない質問が残っている（{line.strip(' -*')}）" for line in questions]
    rows = [line for line in parts.get("決まった例", []) if line.strip().startswith("|")]
    for line in parts.get("決まった例", []):
        if re.match(r"\s*([-*]|\d+[.)．])\s", line):  # 表の外に箇条書きで書かれた例。説明の文は読み飛ばす
            unknown(line)
    head = [cell.strip() for cell in rows[0].strip().strip("|").split("|")] if rows else []
    for line in rows[2:]:
        cells = dict(zip(head, (cell.strip() for cell in line.strip().strip("|").split("|")), strict=False))
        numbers = {k: re.fullmatch(rf"({NUMBER})\D*", v) for k, v in cells.items()}
        results = [k for k in head if k not in labels]
        if len(cells) == len(arguments) + 1 and len(results) == 1 and all(numbers.values()):
            values = {labels[k]: to_number(m[1]) for k, m in numbers.items() if k in labels}
            plan["examples"].append(([values[name] for name in arguments], to_number(numbers[results[0]][1])))
        elif len(results) == 1 and not re.search(r"\d", cells.get(results[0], "")):
            problems.append(f"決まった例の「{line.strip()}」に、人が計算した結果が書かれていない")
        else:
            unknown(line)
    for name in arguments:
        if name not in plan["ranges"]:
            problems.append(f"conditions.md から、{name} の入力の範囲を読み取ることができない")
    for key, title in (("conditions", "条件"), ("cases", "必ず試す場合"), ("examples", "決まった例")):
        if not plan[key] and not (key == "examples" and rows[2:]):
            problems.append(f"conditions.md に「{title}」が無い")
    return plan


def run_tests(folder, module, function, source):
    """source を調べる関数として、テストを別のフォルダで実行し、(記録, pytest の表示) を返す。"""
    with tempfile.TemporaryDirectory() as temporary:
        place = Path(temporary)
        shutil.copy(source, place / f"{module}.py")
        shutil.copy(folder / f"test_{module}.py", place)
        shutil.copy(__file__, place / "check_tests_recorder.py")
        output = place / "records.json"
        environment = {**os.environ, "PYTHONPATH": str(place), "PYTHONIOENCODING": "utf-8",
                       "PYTHONDONTWRITEBYTECODE": "1", "CHECK_MODULE": module, "CHECK_FUNCTION": function,
                       "CHECK_OUTPUT": str(output)}
        command = [sys.executable, "-m", "pytest", f"test_{module}.py", "-q", "--tb=short",
                   "-p", "check_tests_recorder", "-p", "no:cacheprovider"]
        try:
            done = subprocess.run(command, cwd=place, env=environment, capture_output=True,
                                  encoding="utf-8", errors="replace", timeout=300)
        except subprocess.TimeoutExpired:
            sys.exit("テストが300秒以内に終わらなかったので、停止しました。")
        found = json.loads(output.read_text(encoding="utf-8")) if output.is_file() else {}
        return found, done.stdout + done.stderr


def label(data):
    match = re.match(r"条件\d+", data["doc"])
    return match[0] if match else "決まった例" if not data["property"] else "条件の番号が無い"


def number(value):
    return f"{value:,}"


def table(head, rows):
    return ["| " + " | ".join(head) + " |", "|" + "---|" * len(head),
            *("| " + " | ".join(map(str, row)) + " |" for row in rows), ""]


def shown_range(low, high):
    return f"{number(low)} だけ" if low == high else f"{number(low)} から {number(high)}"


def untried_parts(low, high, values):
    """low から high までを10等分し、試した値の間にあるのに1個も試していない区間を、つなげて返す。"""
    size, parts = high - low + 1, []
    if size < 10:
        return parts
    for i in range(10):
        start, end = low + size * i // 10, low + size * (i + 1) // 10 - 1
        if min(values) < start and end < max(values) and not any(start <= value <= end for value in values):
            if parts and parts[-1][1] == start - 1:
                parts[-1][1] = end
            else:
                parts.append([start, end])
    return parts


def missed_inputs(plan, found):
    """正しいテストでも、偶然に試さない範囲や場合が、まれにある。試していない所があるかどうかを返す。"""
    if any(data["result"] != PASS for data in found.values()):
        return False
    tests = [data for data in found.values() if data["property"]]
    if any(not any(case in data["events"] for data in tests) for case in plan["cases"]):
        return True
    return any("を試していない" in problem or "1個も試していない" in problem
               for data in tests if label(data) in plan["conditions"]
               for problem in check_inputs(plan, label(data), data))


def merge(found, again):
    """2回目の記録を1回目に加える。2回とも試していない所だけが、試していない所として残る。"""
    if any(data["result"] != PASS for data in again.values()) or found.keys() != again.keys():
        return again
    for name, data in found.items():
        for argument, (low, high) in again[name]["ranges"].items():
            before = data["ranges"].get(argument, (low, high))
            data["ranges"][argument] = (min(low, before[0]), max(high, before[1]))
            data["values"].setdefault(argument, {}).update(again[name]["values"][argument])
        for case, event in again[name]["events"].items():
            data["events"].setdefault(case, event)
    return found


def check_inputs(plan, key, data):
    """試した入力の範囲と数を、conditions.md と照合して、試していない範囲や、足りない入力の数などの問題の一覧を返す。"""
    if not data["ranges"]:
        return [f"{key}のテストが、調べる関数を呼び出していない"]
    problems, space = [], 1
    for name, (low, high) in {**plan["ranges"], **plan["special"].get(key, {})}.items():
        space *= high - low + 1
        if name not in data["ranges"]:
            continue
        tried_low, tried_high = data["ranges"][name]
        # 「1円増やすと」のような条件に書かれた範囲は、増やす前の値の範囲なので、増やした後の値は全体の範囲と照合する
        inside = plan["ranges"].get(name, (low, high)) if "増や" in plan["conditions"][key] else (low, high)
        if tried_low < inside[0] or tried_high > inside[1]:
            problems.append(f"{key}のテストが、{name} の範囲（{shown_range(*inside)}）の外を試している")
        # 入力を除く決まりがあるときは、端の値そのものを試すことができない場合があるので、範囲の0.5%までの差を許す
        gap = (high - low) * 0.005 if plan["rules"] else 0
        ends = ((low, tried_low > low + gap), (high, tried_high < high - gap))
        missed = [number(end) for end, not_tried in ends if not_tried]
        if missed:
            problems.append(f"{key}のテストが、{name} の範囲の端の {' と '.join(missed)} を試していない")
        for start, end in untried_parts(low, high, [float(value) for value in data["values"][name]]):
            problems.append(f"{key}のテストが、{name} の {shown_range(start, end)} の間を、1個も試していない")
    if data["inputs"] < min(INPUTS, space) / 2:
        problems.append(f"{key}のテストが試した入力が、{number(data['inputs'])}個しか無い")
    return problems


def show_tests(found, plan, source):
    """(表の行, 問題の一覧, 違反か実行の誤りがあるか) を返す。"""
    conditions, names = plan["conditions"], plan["arguments"]
    lines, problems, rows = ["## 1. 条件ごとの結果", ""], [], []
    for key, text in conditions.items():
        tests = [data for data in found.values() if label(data) == key]
        if not tests:
            rows.append([f"{key}: {text}", "テストが無い", "", *("" for _ in names)])
            problems.append(f"{key}のテストが無い")
        for data in tests:
            good = data["result"] == PASS
            ranges = [shown_range(*data["ranges"][n]) if good and n in data["ranges"] else "" for n in names]
            rows.append([f"{key}: {text}", data["result"], number(data["inputs"]) if good else "", *ranges])
            if good:
                problems += check_inputs(plan, key, data)
    for name, data in found.items():
        if label(data) not in conditions:
            rows.append([f"{label(data)}（{name}）", data["result"], "", *("" for _ in names)])
            if data["property"]:
                problems.append(f"テスト {name} が、conditions.md のどの条件に当たるかが分からない")
    calls = [call for data in found.values() if not data["property"] for call in data["calls"]]
    for values, wanted in plan["examples"]:
        shown = f"{plan['function']}({', '.join(map(str, values))})"
        if not any(called == shown for called, _ in calls):
            # 違反した例より後の例は、テストがそこで止まるので試されない。違反が無くなってから調べる
            if any(not data["property"] and data["result"] != PASS for data in found.values()):
                continue
            problems.append(f"決まった例の {shown} を、テストが試していない")
        elif not any(called == shown and result == repr(wanted) for called, result in calls):
            problems.append(f"決まった例の {shown} の結果が、conditions.md の {number(wanted)} と違う")
    lines += table(["条件", "結果", "試した入力の数", *(f"試した {n} の範囲" for n in names)], rows)

    bad = {name: data for name, data in found.items() if data["result"] != PASS}
    if bad:
        lines += ["違反した入力と、実行できない理由", ""]
    for name, data in bad.items():
        lines.append(f"- {label(data)}（{name}）")
        if data["result"] == FAIL and data["last"]:
            lines.append("  - 入力: " + ", ".join(f"{k}={v}" for k, v in data["last"]["input"].items()))
            lines += [f"  - {call} の結果: {answer}" for call, answer in data["last"]["calls"]]
        else:
            lines.append(f"  - {data['message']}")
        problems.append(f"{label(data)}（{name}）が「{data['result']}」である")
    if bad:
        lines.append("")
        return lines, problems, True

    tests = [(label(d), d) for d in found.values() if d["property"]]
    rows = []
    for case in plan["cases"]:
        counts = [d["events"].get(case, (0, "")) for _, d in tests]
        examples = [example for count, example in counts if count]
        rows.append([case, *(number(count) for count, _ in counts),
                     min(examples, key=lambda t: (len(t), t)) if examples else "試していない"])
        if not examples:
            problems.append(f"「{case}」を試していない")
    for name in dict.fromkeys(event for _, d in tests for event in d["events"]):
        if name not in plan["cases"]:
            problems.append(f"テストが記録した「{name}」が、conditions.md の「必ず試す場合」に無い")
    shown, more = show_excluded(found, plan, source)
    problems += more
    lines += ["## 2. 必ず試す場合に当てはまった入力の数", ""]
    lines += table(["場合", *(key for key, _ in tests), "当てはまった入力の例"], rows)
    return lines + shown, problems, False


def show_excluded(found, plan, source):
    """「決まり:」のために、テストがどの入力を除いたかを、表にする。"""
    rows, problems = [], []
    places = {node.name: node for node in ast.walk(ast.parse(source)) if isinstance(node, ast.FunctionDef)}
    for name, data in found.items():
        if not data["property"]:
            continue
        body = places.get(name, ast.Module([], []))
        if any(isinstance(node, ast.Return) for node in ast.walk(body)):
            problems.append(f"{label(data)}のテストが、return を使って、条件を確かめずに終わることがある")
        calls = [node for node in ast.walk(body)
                 if isinstance(node, ast.Call) and ast.unparse(node.func).endswith("assume")]
        if plan["rules"]:
            text = "、".join(f"`{ast.unparse(node.args[0])}`" for node in calls if node.args)
            examples = sorted(set(data["excluded"]), key=lambda t: (len(t), t))[:3]
            rows.append([label(data), text or "無い", " / ".join(examples) or "無い"])
            if not calls:
                problems.append(f"{label(data)}のテストに、決まりに合わない入力を除く assume の行が無い")
        elif calls or data["excluded"]:
            problems.append(f"{label(data)}のテストが、conditions.md に「決まり:」が無いのに、入力を除いている")
    if re.search(r"\.filter\s*\(", source):
        problems.append("テストが、filter を使って入力を除いている")
    if not rows:
        return [], problems
    return ["決まりのために除いた入力", "", *(f"- 決まり: {rule}" for rule in plan["rules"]), "",
            *table(["条件", "残す入力の式", "除いた入力の例"], rows)], problems


def show_wrong(folder, plan):
    module, function, conditions = plan["module"], plan["function"], plan["conditions"]
    lines = ["## 3. わざと誤りを入れたコードの結果", ""]
    files = sorted((folder / "wrong").glob("*.py"))
    if not files:
        return [*lines, "wrong フォルダに、わざと誤りを入れたコードが無い。", ""], [
            "わざと誤りを入れたコードでは、まだ調べていない"]
    rows, problems, found_count, useful = [], [], 0, set()
    for path in files:
        text = path.read_text(encoding="utf-8-sig")
        mistake, reason, example = (re.search(rf"^#\s*{word}\s*[:：]\s*(.+)$", text, re.M)
                                    for word in ("誤り", "根拠", "例"))
        if not mistake or not reason or not example:
            rows.append([path.name, "「# 誤り:」「# 根拠:」「# 例:」のどれかの行が無い", "", "", ""])
            problems.append(f"{path.name} に、誤りの説明、根拠、例のどれかが無い")
            continue
        problems += [f"{path.name} の根拠の文「{quote}」が、requirements.md に無い"
                     for quote in missing_quotes(reason[1], folder)]
        right, wrong = (answer(source, function, example[1]) for source in (folder / f"{module}.py", path))
        found, _ = run_tests(folder, module, function, path)
        states = {data["result"] for data in found.values()}
        hits = list(dict.fromkeys(label(data) for data in found.values() if data["result"] == FAIL))
        if right == wrong:
            verdict = "例の結果が同じなので、誤りを入れたコードになっていない"
        elif not found or ERROR in states:
            verdict = ERROR
        else:
            verdict = "、".join(hits) or "見つからなかった"
        good = bool(hits) and right != wrong and ERROR not in states
        found_count += good
        if good:
            useful.update(hits)
        else:
            problems.append(f"{path.name}（{mistake[1].strip()}）が「{verdict}」である")
        rows.append([f"{path.name}: {mistake[1].strip()}", example[1].strip(), right, wrong, verdict])
    head = ["入れた誤り", "例", f"{module}.py の結果", "誤りを入れたコードの結果", "違反を見つけたテスト"]
    lines += table(head, rows)
    lines += [f"わざと誤りを入れたコード{len(files)}個のうち、{found_count}個で違反が見つかった。", ""]
    problems += [f"{key}のテストは、わざと誤りを入れたコードのどれでも、違反を見つけていない"
                 for key in conditions if key not in useful]
    return lines, problems


def answer(path, function, example):
    """例に書かれた呼び出しを、path の関数で計算する。"""
    try:
        call = ast.parse(example.strip(), mode="eval").body
        if not isinstance(call, ast.Call):
            return "例を計算できない"
        values = [ast.literal_eval(a) for a in call.args]
        named = {k.arg: ast.literal_eval(k.value) for k in call.keywords if k.arg}
        space: dict = {"__name__": path.stem}
        exec(compile(path.read_text(encoding="utf-8-sig"), str(path), "exec"), space)
        return repr(space[function](*values, **named))
    except (SyntaxError, ValueError):
        return "例を計算できない"
    except Exception as error:
        return f"{type(error).__name__} で停止"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) > 2:
        sys.exit("使い方: python check_tests.py [フォルダ]")
    folder = Path(sys.argv[1] if len(sys.argv) == 2 else ".").resolve()
    plan = read_conditions(folder / "conditions.md")
    module, problems = plan["module"], list(plan["problems"])
    for name in ("requirements.md", f"{module}.py", f"test_{module}.py"):
        if not (folder / name).is_file():
            sys.exit(f"{name} がありません。")
    found, output = run_tests(folder, module, plan["function"], folder / f"{module}.py")
    if found and missed_inputs(plan, found):
        again, more_output = run_tests(folder, module, plan["function"], folder / f"{module}.py")
        found = merge(found, again) if again else found
        output += more_output
    lines = [f"# {module}.py のテストの結果", ""]
    if not found:
        lines += ["テストを実行できない。pytest の表示を次に示す。", "", "```", output.strip()[-2000:], "```", ""]
        problems.append("テストを実行できない")
    else:
        shown, more, stop = show_tests(found, plan, (folder / f"test_{module}.py").read_text(encoding="utf-8-sig"))
        lines += shown
        problems += more
        if stop:
            lines += ["違反か、実行できないテストがあるので、2と3は調べていない。", ""]
        else:
            shown, more = show_wrong(folder, plan)
            lines += shown
            problems += more
    lines += ["## まとめ", "", *(f"- 確認が必要: {problem}" for problem in problems)]
    lines += [f"- 開発者が確認する決まり（プログラムでは調べていない）: {rule}" for rule in plan["rules"]]
    if not problems:
        lines.append("- 確認が必要な所は無い。")
    text = "\n".join(lines) + "\n"
    print(text)
    (folder / "result.md").write_text(text, encoding="utf-8", newline="\n")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
