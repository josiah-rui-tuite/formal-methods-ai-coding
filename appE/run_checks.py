"""保存した検査をまとめて実行し、1つでも不合格なら終了コード 1 を返す。

検査が行われたことを示す出力を確認できたときだけ、合格にする。
検査が行われたかどうかが確実に分からない所は、注意事項として表示する。注意事項は人が確認する必要がある。
"""
import ast
import difflib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

SAMPLES = Path(__file__).resolve().parent.parent
TIME_LIMIT = 300  # 1つの検査にかけてよい秒数
CZT_ERROR = re.compile(r"\bERROR\b|Error:|Exception|Syntax error")
Z_DEFINITIONS = ("zed", "schema", "axdef", "gendef")
TLC_WORDS = set("""SPECIFICATION INIT NEXT CONSTANT CONSTANTS CONSTRAINT CONSTRAINTS ACTION_CONSTRAINT
    ACTION_CONSTRAINTS INVARIANT INVARIANTS PROPERTY PROPERTIES SYMMETRY VIEW ALIAS POSTCONDITION
    CHECK_DEADLOCK""".split())
KEYS = {"kind", "folder", "file", "count"}
# 調べる値の範囲を決めるために、別の集合に置き換えることが多い、TLA+ の標準の集合
STANDARD_SETS = {"Nat", "Int", "Real", "Seq", "STRING"}
# 証明を省略する書き方か、証明を省略しても dafny audit が報告しないことがある書き方
UNPROVED = re.compile(r"\b(?:assume|expect|trait)\b|\babstract\s+module\b|\bwitness\s*\*")
ATTRIBUTE = re.compile(r"\{\s*:\s*(\w+)([^{}]*)\}?|(?<![\w'?])@(\w+)(\s*\([^()]*\))?")
# 証明の進め方だけを変え、証明する内容は変えない Dafny の属性。これ以外の属性がファイルにあれば不合格にする
SAFE_ATTRIBUTES = set("""induction inductiontrigger trigger triggers autotriggers nowarn fuel opaque timelimit
    timelimitmultiplier rlimit resourcelimit priority split_here focus isolate_assertions isolateassertions
    vcs_split_on_every_assert vcs_max_cost vcs_max_splits vcs_max_keep_going_splits autocontracts autoreq
    print test testentry tailrecursion nativetype compile id error contradiction ghost abstemious
    transparent warnshadowing autorevealdependencies""".split())
DAFNY_WORDS = {
    "opening": r"/\*", "closing": r"\*/", "line": r"//[^\n]*",
    "literal": r"""@"(?:[^"]|"")*"|"(?:\\.|[^"\\\n])*"|(?<![\w'?])'(?:\\[uU]\{?\w+\}?|\\.|[^'\\\n])'"""}
TLA_WORDS = {"opening": r"\(\*", "closing": r"\*\)", "line": r"\\\*[^\n]*", "literal": r'"(?:\\.|[^"\\\n])*"'}
# pytest を実行し、テストのファイルの中で呼び出された関数の行番号と名前を、record のファイルに記録する
RECORDED_PYTEST = """
import os, sys
import pytest
record, target = sys.argv[1], os.path.normcase(os.path.realpath(sys.argv[2]))
started = set()
def note(code):
    if os.path.normcase(os.path.realpath(code.co_filename)) == target:
        started.add(f"{code.co_firstlineno} {code.co_name}")
if hasattr(sys, "monitoring"):
    watch = sys.monitoring
    watch.use_tool_id(watch.PROFILER_ID, "run_checks")
    def on_start(code, offset):
        note(code)
        return watch.DISABLE
    watch.register_callback(watch.PROFILER_ID, watch.events.PY_START, on_start)
    watch.set_events(watch.PROFILER_ID, watch.events.PY_START)
else:
    sys.setprofile(lambda frame, event, value: note(frame.f_code) if event == "call" else None)
code = pytest.main(sys.argv[2:])
with open(record, "w", encoding="utf-8") as file:
    file.write("\\n".join(sorted(started)))
sys.exit(code)
"""


def tool(name):
    """環境変数に設定したツールの場所を返す。"""
    path = os.environ.get(name, "")
    if not Path(path).is_file():
        raise FileNotFoundError(f"{name} のファイルが見つからない: {path!r}")
    return path


def execute(command, folder, stdin=None):
    """コマンドを実行し、終了コードと出力を返す。"""
    env = {key: value for key, value in os.environ.items() if key not in ("PYTEST_ADDOPTS", "PYTEST_PLUGINS")}
    done = subprocess.run(
        command, cwd=folder, input=stdin, env=env, capture_output=True,
        text=True, encoding="utf-8", errors="replace", timeout=TIME_LIMIT,
    )
    return done.returncode, done.stdout + done.stderr


def count(pattern, output):
    """出力の中で最後に見つかった件数を返す。見つからなければ 0 を返す。"""
    found = re.findall(pattern, output)
    return int(found[-1].replace(",", "")) if found else 0


def read_lines(path):
    """空行を除いて、ファイルの行を返す。"""
    text = (SAMPLES / path).read_text(encoding="utf-8-sig")
    return [line.strip() for line in text.splitlines() if line.strip()]


def remove_comments(text, opening, closing, line, literal):
    """入れ子になったコメントも含めて、コメントを除いた本文を返す。文字列の中の記号は、コメントと数えない。"""
    outside = re.compile(f"(?P<literal>{literal})|{line}|(?P<opening>{opening})", re.DOTALL)
    inside = re.compile(f"(?P<opening>{opening})|{closing}")
    kept, position, depth = [], 0, 0
    while found := (inside if depth else outside).search(text, position):
        if depth:
            depth += 1 if found["opening"] else -1
        else:
            kept += [text[position:found.start()], found["literal"] or " "]
            depth = 1 if found["opening"] else 0
        position = found.end()
    return "".join(kept) + ("" if depth else text[position:])


def z_typecheck(check, folder):
    code, output = execute(
        ["java", "-Duser.language=en", "-jar", tool("CZT_JAR"), "zedtypecheck", check["file"]], folder)
    # 節の見出しだけのファイルでも、CZT は段落を数えるので、定義の数はファイルから数える
    source = re.sub(r"(?<!\\)%.*", "", (folder / check["file"]).read_text(encoding="utf-8-sig"))
    names = re.findall(r"\\begin\{(\w+)\}", source)
    definitions = len([name for name in names if name in Z_DEFINITIONS])
    misspelled = [name for name in names if name not in (*Z_DEFINITIONS, "zsection")
                  and difflib.get_close_matches(name, Z_DEFINITIONS, 1, 0.75)]
    notes = ["Z の定義として読み込まれない環境の名前がある。書き間違いでないかを確認する必要がある: " + "、".join(misspelled)] if misspelled else []
    checked = count(r"Paragraphs = (\d+)", output) > 0 and definitions > 0
    passed = code == 0 and checked and not CZT_ERROR.search(output)
    return passed, f"終了コード {code}、定義の段落 {definitions}件", output, *notes


def zlive(check, folder):
    commands = read_lines(check["input"])
    expected = read_lines(check["expected"])
    if any(re.match(r"(?:load|quit)\b", command, re.IGNORECASE) for command in commands):
        raise ValueError("入力のファイルに load か quit の行がある。この2つはスクリプトが入力するので、ファイルから削除する必要がある")
    script = "\n".join([f'load {check["file"]}', *commands, "quit", ""])
    code, output = execute(
        ["java", "-Duser.language=en", "-jar", tool("CZT_JAR"), "zlive"], folder, script)
    # 出力を、入力を待つ表示（「ticket> 」など）で区切る。最初は load、最後は quit に対する出力である
    answers = re.split(r"^\w+> ", output, flags=re.MULTILINE)[2:]
    results = [" ".join(answer.split()) for answer in answers[:-1] if answer.strip()]
    loaded = "Setting section to" in output and not CZT_ERROR.search(output)
    understood = len(answers) == len(commands) + 1 and not re.search(r"Invalid command|Unknown setting", output)
    passed = code == 0 and loaded and understood and len(expected) > 0 and results == expected
    report = "\n".join([output, "計算の結果:", *results, "期待する結果:", *expected])
    return passed, f"計算の結果 {len(results)}件、期待する結果 {len(expected)}件", report


def tlc_conditions(config, kinds=("INVARIANT", "INVARIANTS", "PROPERTY", "PROPERTIES")):
    """設定ファイルの INVARIANT と PROPERTY に書かれた条件の名前を返す。"""
    names, section = [], ""
    for word in config.split():
        if word in TLC_WORDS:
            section = word
        elif section in kinds:
            names.append(word)
    return names


def tla_modules(path, sources):
    """path と、同じフォルダから読み込むモジュールについて、コメントを除いた本文を sources に加える。"""
    if path.is_file() and path not in sources:
        sources[path] = text = remove_comments(path.read_text(encoding="utf-8-sig"), **TLA_WORDS)
        for names in re.findall(r"\b(?:EXTENDS|INSTANCE)\s+(\w+(?:\s*,\s*\w+)*)", text):
            for name in re.split(r"\s*,\s*", names):
                tla_modules(path.with_name(name + ".tla"), sources)
    return sources


def tlc_doubts(config, model, output):
    """条件が調べられていないおそれがあれば、その理由と、人が確認する注意事項を返す。"""
    source = "\n".join(tla_modules(model, {}).values())
    item = r"\w+(?:\s*\([\s_,]*\))?"
    groups = re.findall(rf"\bCONSTANTS?\s+({item}(?:\s*,\s*{item})*)", source)
    declared = {name for group in groups for name in re.findall(r"\w*[A-Za-z]\w*", group)}
    replaced = [name for name in re.findall(r"\b(\w+)\s*(?:<-|=)", config) if name not in declared]
    # TLC は、-coverage を付けると、調べた不変条件の名前を「<名前 line 12, ...」の形で表示する
    checked = set(re.findall(r"^<(\S+) line \d+", output, re.MULTILINE))
    lost = [name for name in tlc_conditions(config, ("INVARIANT", "INVARIANTS")) if name.split("!")[-1] not in checked]
    if operators := [name for name in replaced if name not in STANDARD_SETS]:
        return "設定ファイルで、CONSTANT と宣言されていない定義を別の物に置き換えている: " + "、".join(operators), []
    if lost:
        return "設定ファイルに書いた条件を、TLC が調べた記録が無い: " + "、".join(lost), []
    notes = ["標準の集合を別の集合に置き換えている: " + "、".join(replaced)] if replaced else []
    if re.search(r"complete state graph search is 1\.", output):
        notes.append("最初の状態から進む操作が、1度も調べられていない")
    return "", notes


def tlc(check, folder):
    model = folder / check["file"]
    settings = model.with_suffix(".cfg")
    text = settings.read_text(encoding="utf-8-sig")
    config = remove_comments(text, **TLA_WORDS)
    conditions = tlc_conditions(config)
    with_deadlock = re.search(
        r"CHECK_DEADLOCK\s+TRUE", config)
    deadlock = [] if with_deadlock else ["-deadlock"]
    with tempfile.TemporaryDirectory() as states:
        code, output = execute(
            ["java", "-cp", tool("TLA2TOOLS_JAR"),
             "tlc2.TLC", *deadlock, "-coverage", "1",
             "-metadir", states, check["file"]], folder)
    found = count(r"([\d,]+) distinct states found", output)
    passed = (code == 0
              and "No error has been found" in output
              and found > 0 and len(conditions) > 0)
    doubt, notes = "", []
    if passed:
        doubt, notes = tlc_doubts(config, model, output)
    narrowed = re.findall(
        r"\b(?:ACTION_)?CONSTRAINTS?\b"
        r"|\bVIEW\b|\bSYMMETRY\b", config)
    if narrowed and "count" not in check:
        notes.append(
            "調べる状態を減らす指定があるのに、"
            "検査の一覧のファイルに count の指定が無い: "
            + "、".join(narrowed))
    detail = (f"終了コード {code}、状態 {found}件、"
              f"条件の指定 {len(conditions)}件")
    return (passed and not doubt, detail,
            f"{output}\n{doubt}", *notes)


def has_check(node, defined, seen):
    """assert や、例外を確認する書き方が、node か、node が使う同じファイルの定義の中にあるかを返す。"""
    for part in ast.walk(node):
        name = getattr(part, "attr", getattr(part, "id", ""))
        called = getattr(part, "func", getattr(part, "exc", None))  # 呼び出す関数か、raise で送出する例外
        called = getattr(called, "attr", getattr(called, "id", ""))
        if isinstance(part, ast.Assert) or re.match(r"assert|(?:fail|raises|warns)$", called, re.IGNORECASE):
            return True
        if name in defined and name not in seen:
            seen.add(name)
            if has_check(defined[name], defined, seen):
                return True
    return False


def test_names(statements):
    """同じ範囲に書かれたテストの名前を返す。if や try の中も調べ、関数とクラスの中は調べない。"""
    names = []
    for node in statements:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names += [node.name] if node.name.lower().startswith("test") else []
        else:
            names += test_names(ast.iter_child_nodes(node))
    return names


def not_started(scope, started, owner=""):
    """ファイルに書かれたテストの関数のうち、実行が1度も始まっていない物の名前を返す。"""
    names = []
    for node in ast.iter_child_nodes(scope):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            marks = [getattr(mark, "func", mark) for mark in node.decorator_list]
            fixture = any("fixture" in (getattr(mark, "attr", ""), getattr(mark, "id", "")) for mark in marks)
            line = min([node.lineno, *(mark.lineno for mark in node.decorator_list)])
            if node.name.startswith("test") and not fixture and f"{line} {node.name}" not in started:
                names.append(owner + node.name)
        else:
            names += not_started(node, started, f"{node.name}::" if isinstance(node, ast.ClassDef) else owner)
    return names


def read_tests(path, output, started):
    """テストのファイルだけを読み、不合格にする理由と、人が確認する注意を返す。"""
    tree, defined = ast.parse(path.read_text(encoding="utf-8-sig")), {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            defined[node.name] = node
        if isinstance(node, ast.ClassDef):
            defined.update({f"{node.name}::{part.name}": part for part in node.body
                            if isinstance(part, ast.FunctionDef)})
        elif isinstance(node, ast.Assign):
            defined.update({target.id: node.value for target in node.targets if isinstance(target, ast.Name)})
    if not has_check(tree, {}, set()):
        return "テストのファイルに、assert などの、条件を確認する文が1つも無い", []
    for scope in [tree, *(node for node in ast.walk(tree) if isinstance(node, ast.ClassDef))]:
        names = test_names(scope.body)
        if len(names) != len(set(names)):
            return "同じ名前のテストがあり、最後の1つしか実行されない", []

    notes, executed = [], set(re.findall(r"^PASSED [^\n]*?\.py::([\w:]+)", output, re.MULTILINE))
    if "pytest_plugins" in {getattr(node, "id", "") for node in ast.walk(tree)}:
        return "pytest の動作を変えるファイルを、pytest_plugins で読み込んでいる", []
    missing = not_started(tree, started)
    if missing and "__test__" not in {getattr(node, "id", "") for node in ast.walk(tree)}:
        return "ファイルに書かれているのに、実行されていないテストがある: " + "、".join(missing), []
    unknown = []
    for test in sorted(executed):
        name = next((name for name in (test, test.split("::")[-1], test.split("::")[0]) if name in defined), "")
        if not name or not has_check(defined[name], defined, {name}):
            unknown.append(test)
    if unknown:
        notes.append("条件を確認する文が、テストのファイルの中に見つからない: " + "、".join(unknown))
    if missing:
        notes.append("__test__ の指定があり、実行されていないテストがある: " + "、".join(missing))
    if "PytestReturnNotNoneWarning" in output:
        notes.append("結果を return で返すテストがある。返した結果は確認されない")
    return "", notes


def pytest(check, folder):
    with tempfile.TemporaryDirectory() as work:
        record, settings = Path(work) / "started.txt", Path(work) / "pytest.ini"
        settings.write_text("[pytest]\n", encoding="utf-8")
        code, output = execute(
            [sys.executable, "-c", RECORDED_PYTEST, str(record), check["file"], "-q", "--tb=short", "-rfEp",
             "--noconftest", "-c", str(settings), f"--rootdir={folder}", "-p", "no:cacheprovider",
             "-W", "default::pytest.PytestReturnNotNoneWarning"], folder)
        started = set(record.read_text(encoding="utf-8").splitlines()) if record.is_file() else set()
    summary = re.findall(r"^.*\b\d+ \w+.* in [\d.]+s.*$", output, re.MULTILINE)
    last = summary[-1] if summary else ""
    passes = count(r"(\d+) passed", last)
    omitted = sum(count(rf"(\d+) {word}", last) for word in ("skipped", "xfailed", "xpassed", "deselected"))
    detail = f"終了コード {code}、合格 {passes}件、skip など {omitted}件"
    if code != 0 or passes == 0 or omitted > 0:
        return False, detail, output
    reason, notes = read_tests(folder / check["file"], output, started)
    return not reason, detail, f"{output}\n{reason}", *notes


def dafny_sources(path, sources):
    """path と、include で読み込むファイルについて、コメントを除いた本文を sources に加える。"""
    if path.resolve() not in sources:
        text = remove_comments(path.read_text(encoding="utf-8-sig"), **DAFNY_WORDS)
        sources[path.resolve()] = re.sub(DAFNY_WORDS["literal"], '""', text)
        for name in re.findall(r'\binclude\s+@?"([^"]+)"', text):
            dafny_sources(path.parent / name, sources)
    return sources


def find_unproved(source):
    """証明を飛ばす書き方か、証明が行われたかどうかが分からない書き方を返す。無ければ空の文字列を返す。"""
    if found := UNPROVED.search(source):
        return found[0]
    for found in ATTRIBUTE.finditer(source):
        name, value = (found[1] or found[3]).lower(), (found[2] or found[4] or "").strip(" ()")
        if name not in SAFE_ATTRIBUTES and not (name == "verify" and value in ("", "true")):
            return found[0]
    return ""


def dafny(check, folder):
    sources = dafny_sources(folder / check["file"], {})
    unproved = find_unproved("\n".join(sources.values()))
    code, output = execute(
        [tool("DAFNY"), "verify",
         "--verify-included-files", check["file"]], folder)
    verified = count(
        r"finished with (\d+) verified, 0 errors", output)
    # audit は include で読み込むファイルを調べないので、
    # すべてのファイルを並べて渡す
    paths = [str(path) for path in sources]
    audit_code, audit = execute(
        [tool("DAFNY"), "audit", *paths], folder)
    audited = (
        audit_code == 0
        and "auditor completed with 0 findings" in audit)
    if not audited:
        output += f"\ndafny audit の結果:\n{audit}"
    if unproved:
        output += (
            "\n証明を省いた箇所か、証明したかどうかが"
            f"分からない書き方がある: {unproved}")
    passed = (code == 0 and verified > 0
              and audited and not unproved)
    detail = f"終了コード {code}、証明 {verified}件"
    return passed, detail, output


KINDS = {"z_typecheck": z_typecheck, "zlive": zlive, "tlc": tlc, "pytest": pytest, "dafny": dafny}
COUNTED = {"z_typecheck": "定義の段落", "zlive": "計算の結果", "tlc": "状態", "pytest": "合格", "dafny": "証明"}


def compare_count(check, result):
    """検査の一覧のファイルに count の指定があれば、実際に調べた件数と照合し、違えば不合格にする。"""
    passed, detail, output, *notes = result
    if passed and "count" in check:
        found = count(rf"{COUNTED[check['kind']]} (\d+)件", detail)
        if found != check["count"]:
            passed = False
            output += f"\n調べた件数が、検査の一覧のファイルの count と違う: {found}件（count は {check['count']}件）"
    return passed, detail, output, *notes


def run(check):
    """1つの検査を実行し、合格したかどうか、内訳、出力、人が確認する注意を返す。"""
    try:
        unknown = set(check) - KEYS - ({"input", "expected"} if check["kind"] == "zlive" else set())
        if unknown:
            raise ValueError("検査の一覧のファイルに、使うことができない項目がある: " + "、".join(sorted(unknown)))
        folder = SAMPLES / check["folder"]
        if not (folder / check["file"]).is_file():
            raise FileNotFoundError(f"検査するファイルが見つからない: {folder / check['file']}")
        return compare_count(check, KINDS[check["kind"]](check, folder))
    except Exception as error:  # 原因にかかわらず、実行できなかった検査は不合格にする
        return False, "実行できなかった", f"{type(error).__name__}: {error}"


def main():
    if len(sys.argv) != 2:
        print("使い方: python run_checks.py <検査の一覧のファイル1つ>")
        return 1
    try:
        checks = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as error:
        print(f"検査の一覧を読むことができない: {error}")
        return 1
    if not isinstance(checks, list) or not checks:
        print("検査の一覧のファイルに、検査が1つも書かれていない")
        return 1
    failed = noted = 0
    for check in checks:
        passed, detail, output, *notes = run(check)
        name = f'{check.get("kind")} {check.get("folder")}/{check.get("file")}' if isinstance(check, dict) else check
        print(f'{"合格" if passed else "不合格"}  {name}（{detail}）', flush=True)
        for note in notes:
            print(f"  注意  {note}", flush=True)
        noted += len(notes)
        if not passed:
            failed += 1
            print(output, flush=True)
    if noted:
        print(f"人が確認する必要がある注意事項が{noted}件ある")
    print(f"{len(checks)}件の検査のうち、不合格は{failed}件")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
