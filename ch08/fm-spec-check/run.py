"""形式手法のツールを実行し、結果、確認済みの条件、作業の時刻を fm-out/ に記録する。

作業フォルダの直下で、次のどれかを実行する。

    run.py start         AI が作業を始めた時刻を記録する
    run.py examples      fm-out/examples の例を判定し、fm-out/verify のファイルは書き方だけを調べる
    run.py stop          AI が作業を止めた時刻と、人に見せる条件のファイルを保存する
    run.py confirm       人が確認した条件として、直前の stop の内容を確定する
    run.py verify        fm-out/verify の検査を実行し、確認済みの条件と今の条件の差分を書く
    run.py keep <file>   修正する前のコードを保存する
    run.py retire <file> 使わなくなった条件のファイルを fm-out/retired-* に移す

start と confirm は作業フォルダのコードの写しも保存し、stop はその写しとの差分を書く。
verify は、fm-out/verify のファイルがすべて、確認済みと記録された内容と同じときだけ検査を始める。
confirm は、1つ前に確認した条件との差分を fm-out/confirm-history.md に追記する。
検査が行われていないと確実に分かるときは、合格と判定しない。行われたかどうかが確実に分からない所は、判定を変えずに、
人が確かめることとして示す。stop は、その一覧を fm-out/04-result.md の末尾にも書く。

環境変数: JAVA_EXE, CZT_JAR, TLA2TOOLS_JAR, DAFNY, FM_PYTHON（Hypothesis をインストールした Python）,
FM_TIMEOUT（1つのファイルの実行にかけてよい秒数の上限。既定は 120）
examples と verify は、合格と判定できない検査か、確認した条件と内容が違うファイルがあれば、終了コード 1 を返す。
"""

import ast
import builtins
import datetime
import difflib
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

ROOT = Path.cwd().resolve()
OUT = ROOT / "fm-out"
TIMES = OUT / "times.md"
PENDING = OUT / "pending"
CODE_BEFORE = OUT / "code-before.zip"
RETIRED = OUT / "retired.md"
HISTORY = OUT / "confirm-history.md"
RESULT = OUT / "04-result.md"
CAUTIONS = "tool-log-cautions.md"
CODE_LIST = "code-list.txt"
KINDS = (".tex", ".zin", ".tla", ".cfg", ".py", ".dfy")
LOG_LIMIT = 12000
CODE_FILE_LIMIT, CODE_TOTAL_LIMIT = 1_000_000, 50_000_000  # 写しを保存する大きさ（バイト）

PASS, VIOLATION, UNPROVED = "合格", "違反", "証明できない"
STOPPED, NOT_RUN = "途中で終わった", "実行していない"
AS_EXPECTED, UNEXPECTED, COMPUTED = "期待どおり", "期待と違う", "計算した"
WELL_FORMED = "書き方に誤りなし"
GOOD = (PASS, AS_EXPECTED, COMPUTED, WELL_FORMED)


def read(path):
    return path.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")


def write(path, text, mode="w"):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open(mode, encoding="utf-8", newline="\n") as stream:
        stream.write(text)


# ---- 時刻の記録 ----

def last_event():
    """(作業の番号, 開始か停止, 時刻) を返す。記録が無ければ (0, "", None)。"""
    rows = re.findall(r"^\| (\d+) \| (開始|停止) \| (\S+) \|", read(TIMES), re.M) \
        if TIMES.exists() else []
    if not rows:
        return 0, "", None
    number, kind, stamp = rows[-1]
    return int(number), kind, datetime.datetime.fromisoformat(stamp)


def record(kind):
    number, previous, stamp = last_event()
    if kind == "開始" and not (previous == "開始" and CODE_BEFORE.exists()):
        save_code()
    now = datetime.datetime.now().astimezone().replace(microsecond=0)
    if stamp is None:
        write(TIMES, "| 作業 | 種類 | 時刻 | 直前の記録からの秒数 | 備考 |\n|---|---|---|---|---|\n")
    seconds = "" if stamp is None else str(int((now - stamp).total_seconds()))
    remark = ""
    if kind == "開始":
        number += 1
        if previous == "開始":
            remark = "前の作業の停止の記録が無い"
        elif previous:
            remark = "秒数は AI が止まっていた時間"
    elif previous == "開始":
        remark = "秒数は AI が作業した時間"
    else:
        remark = "開始の記録が無い"
    write(TIMES, f"| {number} | {kind} | {now.isoformat()} | {seconds} | {remark} |\n", "a")
    print(f"作業{number}の{kind}を {TIMES.relative_to(ROOT).as_posix()} に記録した")


# ---- 条件のファイルの保存と比較 ----

def visible_files(folder):
    """ツールの出力を除いた、下の階層も含むファイル。名前が「.」で始まる物は、検査に使う種類だけを含む。"""
    for path in sorted(folder.rglob("*")):
        parts = path.relative_to(folder).parts
        hidden = "__pycache__" in parts or (
            path.suffix not in KINDS and any(p.startswith(".") for p in parts))
        if path.is_file() and not hidden and not path.name.startswith("tool-log"):
            yield path


# run.py が fm-out に作るフォルダ。条件のファイルとして記録しない。
GENERATED = re.compile(r"pending$|(?:confirmed|retired|before)-\d+$|\.tmp-")


def condition_paths(base):
    """{名前: ファイル}。examples と verify の外にある物は、名前の先頭に root/ を付ける。

    fm-out のほかの場所に書かれた条件と、検査のファイルから読み込む作業フォルダのファイルも含める。
    """
    found = {path.relative_to(base).as_posix(): path
             for folder in ("examples", "verify") for path in visible_files(base / folder)}
    if base != OUT:
        found.update({p.relative_to(base).as_posix(): p for p in visible_files(base / "root")})
        return found
    outside = []
    if OUT.is_dir():
        for path in OUT.iterdir():
            if path.is_dir() and path.name not in ("examples", "verify", "__pycache__") \
                    and not GENERATED.match(path.name):
                outside += [p for p in visible_files(path) if p.suffix in KINDS]
            elif path.is_file() and path.suffix in KINDS:
                outside.append(path)
    outside += reachable([*found.values(), *outside], file_links)
    known = {path.resolve() for path in found.values()}
    for path in outside:
        path = path.resolve()
        if path not in known and ROOT in path.parents and not (
                OUT in path.parents and GENERATED.match(path.relative_to(OUT).parts[0])):
            found["root/" + path.relative_to(ROOT).as_posix()] = path
    return found


def file_links(path):
    """Dafny の include と、ZLive の load で読み込むファイル。

    TLA+ のモジュールは同じフォルダからだけ読み込まれる。Python は、実行したときの記録で調べる。
    """
    if path.suffix == ".dfy":
        return dafny_links(path)
    if path.suffix == ".zin":
        return [(path.parent / name).resolve()
                for name in re.findall(r"^\s*load\s+(\S+)", read(path), re.M)]
    return []


def recorded_files():
    """人が確認した条件の {名前: (確認したフォルダ, 本文)}。同じ名前は、最後に確認した物を使う。"""
    recorded = {}
    for folder in confirmations():
        for name, text in condition_files(folder).items():
            recorded[name] = folder.name, text
    return recorded


def not_recorded(files):
    """files のうち、人が確認したときの内容と同じだと確かめられないファイルの名前。"""
    recorded, names = recorded_files(), []
    for path in sorted(files):
        inside = ROOT in path.parents
        name = path.relative_to(ROOT).as_posix() if inside else str(path)
        key = name.removeprefix("fm-out/")
        if not key.startswith(("examples/", "verify/")) or key == name:
            key = "root/" + name
        if not inside or key not in recorded or recorded[key][1] != read(path):
            names.append(name if inside else f"{path.name}（作業フォルダの外）")
    return names


def condition_files(base):
    """条件、例、モデル、テストのファイルの {名前: 本文}。"""
    return {name: read(path) for name, path in condition_paths(base).items()}


def confirmations():
    """人が確認した条件のフォルダ。番号の順に並べる。"""
    return sorted(OUT.glob("confirmed-*"), key=lambda p: int(p.name.split("-")[1]))


def last_confirmed():
    folders = confirmations()
    return folders[-1] if folders else None


def unconfirmed():
    """fm-out/verify のうち、確認の記録が無いか、記録の後に変わったファイルと、その理由。"""
    recorded = recorded_files()
    problems = []
    for name, text in condition_files(OUT).items():
        if name.startswith("examples/"):
            continue
        shown = name[5:] if name.startswith("root/") else f"fm-out/{name}"
        if name not in recorded:
            problems.append(f"{shown}: 確認の記録が無い")
        elif recorded[name][1] != text:
            problems.append(f"{shown}: 確認の記録（{recorded[name][0]}）の後に変わった")
    return problems


def diff_text(before, after):
    """2つの {名前: 本文} の差分。同じなら空の文字列。"""
    parts = []
    for name in sorted(before.keys() | after.keys()):
        old, new = before.get(name), after.get(name)
        if old != new:
            lines = difflib.unified_diff(
                (old or "").splitlines(), (new or "").splitlines(),
                "前/" + name if old is not None else "（無い）",
                "後/" + name if new is not None else "（無い）", lineterm="")
            parts.append("\n".join(lines) or f"{name}: 空のファイルの追加か削除")
    return "\n".join(parts)


def compare_with_confirmed():
    """確認済みの条件と今の条件を比較し、fm-out/condition-diff.md に書く。(同じか, 説明) を返す。"""
    base = last_confirmed()
    if base is None:
        return False, "人が確認した条件は、まだ無い"
    before, after = condition_files(base), condition_files(OUT)
    changed = [n for n in sorted(before.keys() | after.keys()) if before.get(n) != after.get(n)]
    if changed:
        message = f"人が確認した条件（{base.name}）と違うファイル: " + "、".join(changed)
        body = f"{message}\n\n~~~diff\n{diff_text(before, after)}\n~~~\n"
    else:
        message = body = f"人が確認した条件（{base.name}）と、{len(after)} 個のファイルがすべて同じ"
    write(OUT / "condition-diff.md",
          f"# 確認した条件と今の条件の差分\n\n{body.rstrip()}\n\n{history_summary()}\n")
    return not changed, message


# ---- 確認の履歴 ----

SHOWN_TITLE = "## 人に見せた条件の、confirm の前の変更"

def confirm_count():
    return len(re.findall(r"^## 確認\d+回目", read(HISTORY), re.M)) if HISTORY.exists() else 0


def history_summary():
    shown = len(re.findall(rf"^{SHOWN_TITLE}", read(HISTORY), re.M)) if HISTORY.exists() else 0
    return (f"confirm を実行した回数: {confirm_count()} 回。"
            f"人に見せた条件を、confirm の前に変えた回数: {shown} 回。"
            f"確認ごとの条件の差分: fm-out/{HISTORY.name}")


def add_history(base, folder, now):
    """1つ前に確認した条件 base との差分を追記する。前の記録は変えない。"""
    before = condition_files(base) if base else {}
    changed = [n for n in sorted(before.keys() | now.keys()) if before.get(n) != now.get(n)]
    stamp = datetime.datetime.now().astimezone().replace(microsecond=0).isoformat()
    if base is None:
        body = "最初の確認。確認したファイル: " + "、".join(now)
    elif changed:
        body = (f"1つ前に確認した条件（{base.name}）から変わったファイル: " + "、".join(changed)
                + f"\n\n~~~diff\n{diff_text(before, now)}\n~~~")
    else:
        body = f"1つ前に確認した条件（{base.name}）から変わったファイルは無い"
    append_history(f"## 確認{confirm_count() + 1}回目（{stamp}、{folder.name}）", body)


def append_history(title, body):
    if not HISTORY.exists():
        write(HISTORY, "# 確認の履歴\n\nrun.py が、確認と条件の変更を追記する。\n")
    write(HISTORY, f"\n{title}\n\n{body}\n", "a")


def add_shown_change(shown, now):
    """人に見せた条件を、confirm の前に変えて、もう一度 stop を実行したときの差分を追記する。"""
    if shown == now:
        return
    changed = [n for n in sorted(shown.keys() | now.keys()) if shown.get(n) != now.get(n)]
    stamp = datetime.datetime.now().astimezone().replace(microsecond=0).isoformat()
    append_history(f"{SHOWN_TITLE}（{stamp}）", "変わったファイル: " + "、".join(changed)
                   + f"\n\n~~~diff\n{diff_text(shown, now)}\n~~~")


RESULT_TITLE = "## 確認の回数と、人が確かめること（run.py が書いた記録）"
RESULT_END = "<!-- run.py が書いた記録の終わり -->"


def show_record_in_result():
    """人が2回目の確認で読む 04-result.md の末尾に、確認の回数、履歴の場所、注意を書く。"""
    if not RESULT.exists():
        return
    text = re.sub(rf"\n*^{re.escape(RESULT_TITLE)}$.*?^{re.escape(RESULT_END)}\n?", "\n",
                  read(RESULT), flags=re.M | re.S)
    lines = [f"- {history_summary()}", "- 人が確認を済ませた回数より多いときは、履歴の差分を読む。"]
    for folder in ("examples", "verify"):
        path = OUT / folder / CAUTIONS
        if path.exists():
            lines += ["", read(path).rstrip()]
    write(RESULT, f"{text.rstrip()}\n\n{RESULT_TITLE}\n\n" + "\n".join(lines)
          + f"\n\n{RESULT_END}\n")


def stop():
    number = last_event()[0]
    base = last_confirmed()
    now = condition_files(OUT)
    if PENDING.exists():
        add_shown_change(condition_files(PENDING), now)
        shutil.rmtree(PENDING)
    if now and (base is None or condition_files(base) != now):
        copy_conditions(now, PENDING)
        write(PENDING / CODE_LIST, code_list())
        for path in OUT.glob("0[12]-*.md"):
            shutil.copyfile(path, PENDING / path.name)
        print("条件のファイルを fm-out/pending に保存した。人の確認が済むまで verify を実行してはならない")
    print(compare_with_confirmed()[1])
    print(history_summary())
    show_record_in_result()
    report_code(number)
    record("停止")


def copy_conditions(names, folder):
    source = condition_paths(OUT)
    for name in names:
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source[name], folder / name)


def confirm():
    base = last_confirmed()
    shown = PENDING if PENDING.is_dir() else base
    if shown is None:
        sys.exit("人に見せた条件の記録が無い。先に examples と stop を実行する必要がある")
    now = condition_files(OUT)
    retired = retired_files()
    expected = {name: text for name, text in condition_files(shown).items()
                if name in now or text not in retired.get(name, ())}
    if expected != now:
        names = [n for n in sorted(expected.keys() | now.keys()) if expected.get(n) != now.get(n)]
        sys.exit("人に見せた後で変わった条件のファイルがある: " + "、".join(names)
                 + "\nstop を実行し、もう一度確認を待つ")
    folder = base
    if base is None or condition_files(base) != now:
        number = int(base.name.split("-")[1]) + 1 if base else 1
        folder = OUT / f"confirmed-{number:02}"
        folder.mkdir()
        copy_conditions(now, folder)
        if (shown / CODE_LIST).is_file():  # 人に見せた時点のコードと、後で比較する
            shutil.copyfile(shown / CODE_LIST, folder / CODE_LIST)
        for path in shown.glob("0[12]-*.md"):
            shutil.copyfile(path, folder / path.name)
        print(f"人が確認した条件を fm-out/{folder.name} に保存した")
    if PENDING.is_dir():
        shutil.rmtree(PENDING)
    add_history(base, folder, now)
    print(compare_with_confirmed()[1])
    print(history_summary())
    if last_event()[1] != "開始":
        record("開始")


# ---- 使わなくなった条件のファイル ----

def retired_files():
    """{名前: 移したファイルの本文の一覧}"""
    found = {}
    for folder in OUT.glob("retired-*"):
        for name, text in condition_files(folder).items():
            found.setdefault(name, []).append(text)
    return found


def retire(name):
    path = (ROOT / name).resolve()
    allowed = [OUT / "examples", OUT / "verify"]
    if not any(folder in path.parents for folder in allowed) or not path.is_file():
        sys.exit("fm-out/examples か fm-out/verify にあるファイルを指定する")
    number = 1
    while (OUT / f"retired-{number:02}" / path.relative_to(OUT)).exists():
        number += 1
    moved = OUT / f"retired-{number:02}" / path.relative_to(OUT)
    moved.parent.mkdir(parents=True, exist_ok=True)
    path.rename(moved)
    if not RETIRED.exists():
        write(RETIRED, "| 時刻 | 外したファイル | 移した場所 |\n|---|---|---|\n")
    now = datetime.datetime.now().astimezone().replace(microsecond=0).isoformat()
    before, after = (p.relative_to(ROOT).as_posix() for p in (path, moved))
    write(RETIRED, f"| {now} | {before} | {after} |\n", "a")
    print(f"{before} を {after} に移し、fm-out/{RETIRED.name} に記録した")


# ---- コードの差分 ----

def code_files():
    """fm-out と、名前が「.」で始まる物、外から入れたライブラリを除いた、作業フォルダのファイル。"""
    for folder, children, names in os.walk(ROOT):
        here = Path(folder)
        children[:] = sorted(
            c for c in children
            if not c.startswith(".") and c not in ("node_modules", "__pycache__", "site-packages")
            and here / c != OUT and not (here / c / "pyvenv.cfg").exists())
        for name in sorted(names):
            path = here / name
            if not name.startswith(".") and not path.is_symlink() and path.is_file():
                yield path.relative_to(ROOT).as_posix(), path


def code_list():
    """作業フォルダのコードの、内容のハッシュ値と名前の一覧。"""
    return "".join(f"{code_mark(path)} {name}\n" for name, path in code_files())


def code_mark(path):
    if path.stat().st_size > CODE_FILE_LIMIT:
        return size_and_time(path).replace(" ", "_")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def code_changed(files):
    """files のうち、人が条件を確認した後に変わったコード。記録が無ければ None を返す。"""
    base = last_confirmed()
    if base is None or not (base / CODE_LIST).is_file():
        return None
    before = {}
    for line in read(base / CODE_LIST).splitlines():
        mark, _, name = line.partition(" ")
        before[name] = mark
    names = {path.relative_to(ROOT).as_posix(): path for path in files}
    return [name for name, path in sorted(names.items()) if before.get(name) != code_mark(path)]


def save_code():
    """作業を始めた時点のコードの写しを保存する。大きい物は、大きさと更新の時刻だけを残す。"""
    OUT.mkdir(parents=True, exist_ok=True)
    total, listing = 0, []
    with zipfile.ZipFile(CODE_BEFORE, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, path in code_files():
            size = path.stat().st_size
            if size > CODE_FILE_LIMIT or total + size > CODE_TOTAL_LIMIT:
                listing.append(f"{size_and_time(path)} {name}")
                continue
            total += size
            data = path.read_bytes()
            listing.append(f"{hashlib.sha256(data).hexdigest()} {name}")
            archive.writestr("code/" + name, data)
        archive.writestr("list.txt", "\n".join(listing))


def size_and_time(path):
    return f"{path.stat().st_size}-{path.stat().st_mtime_ns}"


def report_code(number):
    """作業を始めた時点からのコードの変更を、fm-out/code-diff-NN.md に書く。"""
    if not CODE_BEFORE.exists():
        print("作業を始めた時点のコードの写しが無いので、コードの差分を書いていない")
        return
    with zipfile.ZipFile(CODE_BEFORE) as archive:
        lines = archive.read("list.txt").decode().splitlines()
        marks = {name: mark for mark, name in (line.split(" ", 1) for line in lines)}
        saved = {n[5:]: archive.read(n) for n in archive.namelist() if n.startswith("code/")}
    kept = OUT / f"before-{number:02}"
    for path in kept.rglob("*"):
        if path.is_file():
            saved.setdefault(path.relative_to(kept).as_posix(), path.read_bytes())
    now = dict(code_files())
    groups = {"変えたファイル": [], "新しく作ったファイル": [], "消したファイル": []}
    before, after, unseen = {}, {}, []
    for name in sorted(marks.keys() | now.keys()):
        path = now.get(name)
        if name in marks and path:
            mark = size_and_time(path) if "-" in marks[name] \
                else hashlib.sha256(path.read_bytes()).hexdigest()
            if mark == marks[name]:
                continue
            groups["変えたファイル"].append(name)
        else:
            groups["新しく作ったファイル" if path else "消したファイル"].append(name)
        old = saved.get(name)
        large = path is not None and path.stat().st_size > CODE_FILE_LIMIT
        new = path.read_bytes() if path and not large else None
        if large or (name in marks and old is None) or b"\0" in (old or b"") + (new or b""):
            unseen.append(name)
            continue
        for texts, data in ((before, old), (after, new)):
            if data is not None:
                texts[name] = data.decode("utf-8", "replace").replace("\r\n", "\n")
    if not any(groups.values()):
        print("作業を始めた時点から、コードは変わっていない")
        return
    lines = [f"- {title}: " + "、".join(names) for title, names in groups.items() if names]
    if unseen:
        lines.append("- 大きいか、文字のファイルでないので、内容の差分を示していないファイル: "
                     + "、".join(unseen))
    report = OUT / f"code-diff-{number:02}.md"
    write(report, f"# 作業{number}の間に変わったコード\n\n" + "\n".join(lines)
          + f"\n\n~~~diff\n{diff_text(before, after)}\n~~~\n")
    print("\n".join(lines) + f"\nコードの差分を fm-out/{report.name} に書いた")


def keep(name):
    path = (ROOT / name).resolve()
    if ROOT not in path.parents or OUT in path.parents or not path.is_file():
        sys.exit("作業フォルダの中の、fm-out の外にあるコードのファイルを指定する")
    copy = OUT / f"before-{last_event()[0]:02}" / path.relative_to(ROOT)
    if not copy.exists():
        copy.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, copy)
    print(f"修正する前のコード: {copy.relative_to(ROOT).as_posix()}")


# ---- ツールの実行 ----

class Missing(Exception):
    """ツールが見つからない。"""


def tool(variable, command=None):
    value = os.environ.get(variable) or (shutil.which(command) if command else None)
    if not value:
        raise Missing(f"環境変数 {variable} が設定されていない")
    if not Path(value).is_file():
        raise Missing(f"環境変数 {variable} に設定した場所にファイルが無い")
    return str(Path(value).resolve())


def java(*options):
    return [tool("JAVA_EXE", "java"), "-Duser.language=en", "-Dfile.encoding=UTF-8",
            "-Dstdout.encoding=UTF-8", *options]


def czt(*arguments):
    return java("-jar", tool("CZT_JAR"), *arguments)


def kill_tree(process):
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        os.killpg(process.pid, signal.SIGKILL)
    process.wait()


class Runner:
    def __init__(self, target, scratch):
        self.target, self.scratch = target, scratch
        self.log = target / "tool-log.md"
        self.rows, self.notes, self.cautions, self.count = [], [], [], 0
        self.limit = int(os.environ.get("FM_TIMEOUT", "120"))
        self.round = (read(self.log).count("\n# 実行 ") if self.log.exists() else 0) + 1
        self.stamp = datetime.datetime.now().astimezone().replace(microsecond=0).isoformat()
        write(self.log, f"\n# 実行 {self.round}回目（{self.stamp}）\n\n", "a")

    def call(self, label, args, stdin=b""):
        """(終了コード, 標準出力, 標準エラー, 秒) を返す。時間切れの終了コードは None。"""
        self.count += 1
        inherited = {k: v for k, v in os.environ.items() if not k.startswith("PYTEST_")}
        env = dict(inherited, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8",
                   PYTHONPATH=os.pathsep.join((str(ROOT), str(self.scratch))), COLUMNS="120",
                   FM_RECORD=str(self.scratch / "record.json"), FM_ROOT=str(ROOT),
                   HYPOTHESIS_STORAGE_DIRECTORY=str(self.scratch / "hypothesis"))
        files = [self.scratch / f"{self.count}.{kind}" for kind in ("in", "out", "err")]
        files[0].write_bytes(stdin)
        start = time.monotonic()
        with files[0].open("rb") as source, files[1].open("wb") as out, \
                files[2].open("wb") as err:
            process = subprocess.Popen(args, cwd=self.target, stdin=source, stdout=out,
                                       stderr=err, env=env, start_new_session=os.name != "nt")
            try:
                code = process.wait(timeout=self.limit)
            except subprocess.TimeoutExpired:
                kill_tree(process)
                code = None
        seconds = time.monotonic() - start
        texts = [read(path).replace(str(ROOT), ".") for path in files[1:]]
        whole = "\n".join(t for t in texts if t.strip())
        if len(whole) > LOG_LIMIT:
            full = self.target / f"tool-log-{self.round}-{self.count}.txt"
            write(full, whole)
            whole = (whole[:LOG_LIMIT // 2] + f"\n...（中略。全文は {full.name}）...\n"
                     + whole[-LOG_LIMIT // 2:])
        ended = f"なし（{self.limit} 秒で打ち切り）" if code is None else code
        write(self.log, f"### {label}\n\n終了コード {ended}、経過 {seconds:.1f} 秒\n\n"
                        f"~~~\n{whole.strip()}\n~~~\n\n", "a")
        return code, texts[0], texts[1], seconds

    def check(self, path, name, make_args, judge, stdin=b""):
        """1つのファイルを実行し、判定の行を加える。judge は (判定, 根拠, 注意...) を返す。"""
        seconds = 0.0
        try:
            code, out, err, seconds = self.call(f"{name} {path.name}", make_args(path), stdin)
            timeout = STOPPED, f"実行の時間が上限の {self.limit} 秒を超えたので打ち切った"
            result = timeout if code is None else judge(code, out, err)
        except Missing as reason:
            result = NOT_RUN, str(reason)
        except OSError as reason:
            result = NOT_RUN, f"起動できない（{reason.strerror}）"
        verdict, reason, *cautions = result
        self.rows.append((path.name, name, verdict, str(reason), f"{seconds:.1f}"))
        self.cautions += [f"{path.name}: {caution}" for caution in cautions]

    def finish(self, verifying=False, form_only=False):
        good = all(row[2] in GOOD for row in self.rows)
        if not self.rows:
            good = False
            self.notes.append("実行した検査が無い")
        elif verifying and not any(row[2] in (PASS, AS_EXPECTED) for row in self.rows):
            good = False
            self.notes.append("合格と判定した条件が1つも無い")
        elif verifying and any(row[2] == COMPUTED for row in self.rows):
            good = False
            self.notes.append("「計算した」の行は、期待する結果が書かれていないので、合格に数えない")
        lines = ["| ファイル | ツール | 判定 | 根拠 | 秒 |", "|---|---|---|---|---|"]
        lines += ["| " + " | ".join(row).replace("\n", " ") + " |" for row in self.rows]
        lines += ["", *(f"- {note}" for note in self.notes)]
        listing = "\n".join(f"- {caution}" for caution in self.cautions) or "- 無し"
        if self.cautions:
            lines += ["", "人が確かめること（判定は変えていない）:", "", listing]
        if not form_only:
            name = self.target.relative_to(ROOT).as_posix()
            write(self.target / CAUTIONS, f"{name} の実行 {self.round}回目（{self.stamp}）で、"
                                          f"人が確かめること:\n\n{listing}\n")
        text = "\n".join(lines).rstrip()
        write(self.log, f"## 判定の一覧（実行 {self.round}回目）\n\n{text}\n", "a")
        print(text)
        print(f"\nツールの出力: {self.log.relative_to(ROOT).as_posix()}")
        return good


# ---- 検査の対象になっていないファイル ----

def reachable(starts, links):
    """starts から links をたどって届くファイル。"""
    found, waiting = set(), list(starts)
    while waiting:
        path = waiting.pop()
        if path not in found and path.is_file():
            found.add(path)
            waiting += links(path)
    return found


def tla_links(path):
    text = tla_code(path)
    names = re.findall(r"\bINSTANCE\s+(\w+)", text)
    for group in re.findall(r"\bEXTENDS\s+(\w+(?:\s*,\s*\w+)*)", text):
        names += re.split(r"\s*,\s*", group)
    return [path.with_name(name + ".tla") for name in names]


def dafny_links(path):
    names = re.findall(r'\binclude\s+@?"([^"]+)"', dafny_code(path))
    return [(path.parent / name).resolve() for name in names]


def find_unused(runner):
    """検査を書いたファイルなのに実行されない物を「実行していない」の行にする。"""
    top = runner.target
    models = reachable([p for p in top.glob("*.tla") if p.with_suffix(".cfg").is_file()], tla_links)
    proofs = reachable(top.glob("*.dfy"), dafny_links)
    others = []
    used = {name.split(".")[-1] for p in top.glob("test_*.py") for name in imported_names(p)}
    for path in visible_files(top):
        direct, reason = path.parent == top, ""
        if path.suffix == ".py":
            tests = bool(defined_tests(path))
            if direct and path.name.startswith("test_"):
                continue
            if tests and path.stem in used:
                runner.cautions.append(f"{path.relative_to(top).as_posix()}: 単独では実行していない。"
                                       "中のテストが、読み込んだ側のテストで実行されているかを確かめる")
            elif tests:
                reason = "テストは、フォルダの直下の、名前が test_ で始まるファイルに書く"
            else:
                others.append(path)
        elif path.suffix == ".tla" and path not in models:
            reason = "同じ名前の cfg が無く、実行するモデルからも使われていない"
        elif path.suffix == ".cfg" and not path.with_suffix(".tla").is_file():
            reason = "同じ名前の tla が無い"
        elif path.suffix == ".dfy" and path not in proofs:
            reason = "フォルダの直下に無く、直下の dfy からも include されていない"
        elif path.suffix in (".tla", ".cfg", ".tex", ".zin") and not direct:
            reason = "フォルダの直下に無い"
        elif path.suffix not in KINDS:
            others.append(path)
        if reason:
            runner.rows.append((path.relative_to(top).as_posix(), "無し", NOT_RUN, reason, "0.0"))
    if others:
        runner.notes.append("検査のファイルではないと判断し、実行しなかったファイル: "
                            + "、".join(p.relative_to(top).as_posix() for p in others))


# ---- Z ----

Z_PARTS = ("zsection", "zed", "axdef", "schema", "gendef", "syntax", "theorem")


def judge_z_types(path):
    unread = [name for name in re.findall(r"^\s*\\begin\{(\w+)\}", read(path), re.M)
              if name not in Z_PARTS and difflib.get_close_matches(name, Z_PARTS, 1, 0.75)]

    def judge(code, out, err):
        if code or re.search(r"\bERROR\b|Exception", out + err):
            return STOPPED, "型検査で誤りが見つかった"
        count = re.search(r"Paragraphs = (\d+)", out + err)
        if not count or count[1] == "0":
            return STOPPED, "型検査をした Z の段落が無い"
        cautions = ["Z の段落として読まれない環境がある。段落の名前の書き間違いでないかを確かめる: "
                    + "、".join(unread)] if unread else []
        return (WELL_FORMED, f"{count[1]} 個の段落の型検査に合格した。条件が成り立つかは調べていない",
                *cautions)
    return judge


def judge_zlive(commands, expected, mistakes, cautions):
    def judge(code, out, err):
        answers = re.split(r"^\w+> ", out, flags=re.M)[1:]
        found, wrong, broken, lost, no_state = [], [], [], [], False
        for number, command in enumerate(commands):
            answer = answers[number] if number < len(answers) else ""
            if "no more solutions" in answer:
                result = "解なし"
            elif re.match(r"\s*1: ", answer):
                result = "解あり"
            elif command.split()[0] in ("load", "undo", "reset", "set") \
                    and not re.search(r"error|exception|unknown|cannot|not ", answer, re.I):
                no_state = False
                continue
            else:
                result = "判定できない"
                broken.append(command)
            want = expected.get(number)
            found.append(f"`{command.replace('|', '/')}` は{result}"
                         + (f"（期待は{want}）" if want else ""))
            if command.split()[0] == "do":
                no_state = result == "解なし"
            elif command.startswith(";") and no_state and want:
                lost.append(command)
            if want and want != result:
                wrong.append(command)
        text = "、".join(found) or "計算した行が無い"
        if mistakes:
            return STOPPED, "、".join(mistakes) + "。" + text
        if broken or not found or code:
            return STOPPED, text
        if lost:
            return STOPPED, f"`do` が解なしなので、続く `{lost[0]}` を計算する状態が無い。{text}"
        if wrong:
            return UNEXPECTED, text, *cautions
        return (AS_EXPECTED if expected else COMPUTED), text, *cautions
    return judge


def run_z(runner):
    for path in sorted(runner.target.glob("*.tex")):
        runner.check(path, "Z の型検査", lambda p: czt("zedtypecheck", p.name),
                     judge_z_types(path))


MARK = re.compile(r"#\s*期待\s*(?:[（(][^（）()]*[）)]\s*)?[:：]\s*(解あり|解なし)(?=$|[\s（(、。])")
# コロンの後に結果らしい語があるのに、MARK の形になっていない行。
WRONG_MARK = re.compile(
    r"期待[^:：=＝]*[:：=＝]\s*(?:解\s*(?:あり|なし|無|有)|あり|なし|無し|有り)|^#\s*期待\s*解(?:あり|なし|無し|有り)$")
MAYBE_MARK = re.compile(r"解(?:あり|なし|無|有)|期待(?:値|結果|する値|する結果)?\s*[:：=＝]|^#\s*期待\s")


def read_comment(line):
    """`#` の行を (期待する結果, 誤り, 注意) に分ける。

    「# 期待（解釈B）: 解なし」のように、括弧の説明が付いた行も期待の印として読む。
    コロンの後に結果らしい語があるのに印の形でない行は、期待と結果の比較が行われないので、誤りにする。
    印か説明の文かを区別できない行は、判定を変えずに注意にする。誤りにすると正しい説明の文が不合格に
    なり、何も示さないと印の書き間違いに気づけないためである。
    """
    if mark := MARK.match(line):
        return mark[1], "", ""
    if "期待" not in line:
        return "", "", ""
    if WRONG_MARK.search(line):
        return "", f"期待の印の書き方が違う（{line}）", ""
    return "", "", f"期待の印と扱っていないコメントがある（{line}）" if MAYBE_MARK.search(line) else ""


def run_zlive(runner, verifying):
    for path in sorted(runner.target.glob("*.zin")):
        commands, expected, mistakes, cautions, want = [], {}, [], [], ""
        for line in map(str.strip, read(path).splitlines()):
            mark, mistake, doubt = read_comment(line)
            mistakes += [mistake] if mistake else []
            cautions += [doubt] if doubt else []
            if line.startswith("#"):
                if want and mark:
                    cautions.append(f"1つの命令の前に期待の印が2つ以上ある（{line}）。最後の印を使った")
                want = mark or want
            elif line and line != "quit":
                if re.match(r"(?:undo|reset)\s+\S", line):
                    mistakes.append(f"`{line.split()[0]}` の後に余分な文字がある")
                if want and line.split()[0] in ("load", "undo", "reset", "set"):
                    mistakes.append(f"結果を計算しない `{line}` の前に期待の印がある")
                elif want:
                    expected[len(commands)] = want
                want = ""
                commands.append(line)
        if want:
            mistakes.append("期待の印の後に命令が無い")
        if verifying and (names := not_recorded(p for p in file_links(path) if p.is_file())):
            mistakes.append("人が確認した記録が無いファイルか、確認の後に変わったファイルを load している: "
                            + "、".join(names))
        runner.check(path, "ZLive", lambda _: czt("zlive"),
                     judge_zlive(commands, expected, mistakes, cautions),
                     "\n".join([*commands, "quit", ""]).encode())


# ---- TLA+ ----

def tla_code(path):
    """コメントを除いた本文。(* *) は入れ子になる。対応する印が無い (* と *) は、本文に残す。"""
    text, kept, place, depth = read(path), [], 0, 0
    outside = re.compile(r'"(?:\\.|[^"\\\n])*"|\(\*|\\\*[^\n]*')
    inside = re.compile(r"\(\*|\*\)")
    while mark := (inside if depth else outside).search(text, place):
        if not depth:
            kept.append(text[place:mark.end()] if mark[0][0] == '"' else text[place:mark.start()] + " ")
        depth += {"(*": 1, "*)": -1}.get(mark[0], 0)
        place = mark.end()
    return "".join(kept) + ("(*" if depth else text[place:])


TLC_WORDS = {
    "SPECIFICATION", "INIT", "NEXT", "CONSTANT", "CONSTANTS", "CONSTRAINT", "CONSTRAINTS",
    "ACTION_CONSTRAINT", "ACTION_CONSTRAINTS", "INVARIANT", "INVARIANTS", "PROPERTY",
    "PROPERTIES", "SYMMETRY", "VIEW", "ALIAS", "POSTCONDITION", "CHECK_DEADLOCK"}


def tlc_conditions(config, kinds=("INVARIANT", "INVARIANTS", "PROPERTY", "PROPERTIES")):
    """cfg の INVARIANT と PROPERTY に書かれた条件の名前。"""
    names, section = [], ""
    for word in config.split():
        if word in TLC_WORDS:
            section = word
        elif section in kinds:
            names.append(word)
    return names


# 調べる値の範囲を決めるために、別の集合に置き換えることが多い、標準のモジュールの集合。
STANDARD_SETS = {"Nat", "Int", "Real", "Seq", "STRING"}


def replaced_definitions(path, config):
    """cfg で値を与えた名前のうち、モデルで CONSTANT と宣言されていない物。"""
    source = "\n".join(tla_code(p) for p in reachable([path], tla_links))
    item = r"\w+(?:\s*\([\s_,]*\))?"
    declared = {name for group in re.findall(rf"\bCONSTANTS?\s+({item}(?:\s*,\s*{item})*)", source)
                for name in re.findall(r"\w*[A-Za-z]\w*", group)}
    names = re.findall(r"\b(\w+)\s*(?:<-|=)", config)
    return [name for name in dict.fromkeys(names) if name not in declared]


def judge_tlc(path, verifying):
    config, module = tla_code(path.with_suffix(".cfg")), tla_code(path)
    names, invariants = tlc_conditions(config), tlc_conditions(config, ("INVARIANT", "INVARIANTS"))
    assumed = len(re.findall(r"^\s*ASSUME\b", module, re.M))
    replaced = replaced_definitions(path, config)
    unread = any(mark in text for text in (config, module) for mark in ("(*", "*)"))

    def judge(code, out, err):
        text = out + err
        states = re.findall(r"([\d,]+) distinct states found", text)
        size = f"調べた状態は {states[-1]} 個" if states else "状態の数は不明"
        broken = re.search(r"Error: (.*(?:violated|Deadlock reached|is false).*)", text)
        if broken:
            return VIOLATION, f"{broken[1].strip()} {size}"
        if code or "Model checking completed. No error has been found." not in text:
            first = re.search(r"(?:\*\*\* )?(?:Error|Errors): ?.*", text)
            return STOPPED, "TLC の検査が途中で終わった。" + (first[0].strip()[:150] if first else "")
        if not names and (verifying or not assumed):
            return STOPPED, "cfg の INVARIANT か PROPERTY に、調べる条件の名前が無い"
        if not states or states[-1] == "0":
            return STOPPED, "調べた状態が無い"
        if unread:
            return STOPPED, "コメントの印 (* と *) の対応が分からず、調べた条件を確かめられない"
        if operators := [name for name in replaced if name not in STANDARD_SETS]:
            return STOPPED, "cfg で、CONSTANT と宣言されていない定義を別の物に置き換えている: " \
                + "、".join(operators) + "。置き換えた後の条件か操作だけを調べている"
        # 調べた不変条件は、TLC が -coverage の記録に名前を書く
        checked = set(re.findall(r"^<(\S+) line \d+", out, re.M))
        if lost := [n for n in invariants if n.split("!")[-1] not in checked]:
            return STOPPED, "cfg に書いた条件を、TLC が調べた記録が無い: " + "、".join(lost)
        depth, cautions = re.search(r"complete state graph search is (\d+)", text), []
        if names and depth and depth[1] == "1":
            cautions.append("最初の状態から進む操作が、1度も調べられていない")
        if re.search(r"^\s*(ACTION_)?CONSTRAINTS?\b", config, re.M):
            cautions.append("CONSTRAINT で除いた状態がある。除いた範囲を確かめる")
        for word in re.findall(r"^\s*(VIEW|SYMMETRY)\b", config, re.M):
            cautions.append(f"{word} で同じと扱い、調べなかった状態がある。違反する状態が隠れていないかを確かめる")
        if replaced:
            cautions.append("標準の集合を置き換えている: " + "、".join(replaced) + "。値の範囲を確かめる")
        reason = f"調べた条件は {'、'.join(names)}。{size}" if names else f"ASSUME {assumed} 件が成り立つ"
        return PASS, reason, *cautions
    return judge


def tla_java(runner, path, *options):
    work = runner.scratch / ("java-" + path.stem)
    work.mkdir()
    return java(f"-Djava.io.tmpdir={work}", "-XX:+UseParallelGC", "-cp", tool("TLA2TOOLS_JAR"),
                *options, path.name)


def tlc_args(runner, path):
    config = path.with_suffix(".cfg")
    allowed = [] if re.search(r"CHECK_DEADLOCK\s+TRUE", tla_code(config)) else ["-deadlock"]
    return tla_java(runner, path, "tlc2.TLC", *allowed, "-coverage", "1", "-workers", "1", "-cleanup", "-metadir",
                    str(runner.scratch / f"states-{path.stem}"), "-config", config.name)


def run_tlc(runner, verifying):
    for path in sorted(runner.target.glob("*.tla")):
        if path.with_suffix(".cfg").is_file():
            runner.check(path, "TLC", lambda p: tlc_args(runner, p), judge_tlc(path, verifying))
        else:
            runner.notes.append(f"{path.name} には同じ名前の cfg が無いので、単独では実行していない")


# ---- Hypothesis ----

# pytest と一緒に読み込み、合格したテスト、読み込んだファイル、呼び出した関数を書き出す。
RECORD_PLUGIN = """
import json
import os
import site
import sys
import sysconfig

import pytest

ROOT = os.path.join(os.path.realpath(os.environ["FM_ROOT"]), "")
passed, returned, called, opened, started = set(), set(), set(), set(), set()
plugins = set()
monitor = getattr(sys, "monitoring", None)
tool = next((n for n in (4, 5, 1, 2, 0) if monitor and monitor.get_tool(n) is None), None)


def on_start(code, offset):
    if code.co_flags & 1:  # 関数だけを数え、モジュールとクラスの本体を除く
        path = os.path.realpath(code.co_filename)
        if path.startswith(ROOT):
            called.add((path, code.co_name, code.co_firstlineno))
    return monitor.DISABLE


if tool is not None:
    monitor.use_tool_id(tool, "fm-spec-check")
    monitor.register_callback(tool, monitor.events.PY_START, on_start)


def on_event(event, args):  # 読んだファイルと、起動した別のプログラムを記録する
    if event == "open" and isinstance(args[0], (str, bytes)):
        mode, flags = args[1], args[2] or 0
        if not (set("wax") & set(mode) if mode else flags & (os.O_WRONLY | os.O_RDWR)):
            opened.add(os.path.abspath(os.fsdecode(args[0])))
    elif event in ("subprocess.Popen", "os.system", "os.exec", "os.posix_spawn", "os.spawn",
                   "os.fork", "os.startfile", "_winapi.CreateProcess"):
        frame = sys._getframe(1)
        while frame and frame.f_globals.get("__name__") != "platform":
            frame = frame.f_back
        if frame is None:  # 標準の platform が OS の版を調べるために起動する物は除く
            started.add(event)


sys.addaudithook(on_event)


def pytest_configure(config):
    if hasattr(pytest, "PytestReturnNotNoneWarning"):
        config.addinivalue_line("filterwarnings", "always::pytest.PytestReturnNotNoneWarning")


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_protocol(item):  # fixture の準備と後始末の中の呼び出しも記録する
    if tool is not None:
        monitor.set_events(tool, monitor.events.PY_START)
    yield
    if tool is not None:
        monitor.set_events(tool, 0)


def pytest_runtest_logreport(report):
    if report.when == "call" and report.passed:
        passed.add(report.nodeid)


def pytest_warning_recorded(warning_message, nodeid):
    if warning_message.category.__name__ == "PytestReturnNotNoneWarning":
        returned.add(nodeid)


def pytest_sessionfinish(session):
    for _, plugin in session.config.pluginmanager.list_name_plugin():
        path = getattr(plugin, "__file__", None) or getattr(
            sys.modules.get(type(plugin).__module__), "__file__", None)
        if path and os.path.realpath(path) != os.path.realpath(__file__):
            plugins.add(os.path.realpath(path))
    files = {getattr(m, "__file__", None) for m in list(sys.modules.values())}
    record = {"loaded": sorted(f for f in files if isinstance(f, str)), "called": sorted(called),
              "passed": sorted(passed), "returned": sorted(returned),
              "monitored": tool is not None, "plugins": sorted(plugins),
              "opened": sorted(opened), "started": sorted(started),
              "library": sorted({sys.prefix, sys.base_prefix, site.getusersitepackages(),
                                 *site.getsitepackages(), *sysconfig.get_paths().values()})}
    with open(os.environ["FM_RECORD"], "w", encoding="utf-8") as stream:
        json.dump(record, stream)
"""
# 読み込んだファイルの記録だけでは、コードを使ったかどうかが分からない書き方。
INDIRECT = r"\b(?:importlib|runpy|subprocess|multiprocessing|__import__|sys\.modules)\b" \
           r"|\b(?:exec|eval|open|read_text|system|popen)\("


def loaded_code(target, record):
    """テストが読み込んで呼び出した、fm-out の外にあるコードの説明。"""
    unknown = "作業フォルダのコードを読み込んだかは確認できない"
    code, found = dict(code_files()), {}
    for line in record["loaded"]:
        path = Path(line).resolve()
        if ROOT in path.parents and path.name != "conftest.py" and path.stat().st_size:
            name = path.relative_to(ROOT).as_posix()
            if name in code:
                found[name] = sorted({f for p, f, _ in record["called"] if Path(p) == path})
    if found and not record["monitored"]:
        return "読み込んだコード: " + "、".join(found) + "（関数を呼び出したかは記録していない）"
    used = [f"{name}（呼び出した関数: {'、'.join(names)}）" for name, names in found.items() if names]
    if used:
        return "読み込んだコード: " + "、".join(used)
    if found:
        return "作業フォルダのコードを調べたかは確認できない（" + "、".join(found) \
            + " を読み込んだが、テストの中で関数を呼び出した記録が無い）"
    if any(re.search(INDIRECT, read(path)) for path in target.rglob("*.py")):
        return unknown
    return "作業フォルダのコードは読み込んでいない"


def in_library(path, record):
    """Python に入れたライブラリか、標準のモジュールのファイルか。"""
    folders = {Path(line).resolve() for line in record["library"]}
    return bool({"site-packages", "dist-packages"} & set(path.parts) or folders & set(path.parents))


def files_read(record):
    """テストの実行中に読んだファイルを、(条件かもしれない物, 作業フォルダのコード) に分ける。"""
    code, conditions, used = dict(code_files()), set(), set()
    for line in {*record["loaded"], *record["opened"]}:
        path = Path(line).resolve()
        if (path.suffix == ".pyc" and "__pycache__" in path.parts) or not path.is_file():
            continue
        if OUT in path.parents:
            if not path.relative_to(OUT).parts[0].startswith(".tmp-"):
                conditions.add(path)
        elif in_library(path, record):
            continue
        elif ROOT in path.parents:
            (used if path.relative_to(ROOT).as_posix() in code else conditions).add(path)
        elif path.suffix == ".py":
            conditions.add(path)
    return conditions, used


def doubt_about_files(record):
    """テストが読んだファイルについて、(合格と判定しない理由, 注意の一覧) を返す。"""
    if record is None:
        return "テストが読み込んだファイルの記録が無い", []
    conditions, used = files_read(record)
    if names := not_recorded(conditions):
        return "人の確認の記録に無いか、確認の後に変わったファイルを読み込んだ: " + "、".join(names), []
    if record["started"]:
        return "テストが別のプログラムを起動した。そのプログラムが読み込むファイルを調べることができない", []
    changed = code_changed(used)
    if changed is None:
        return "", ["条件を確認したときのコードの記録が無い。読み込んだコードに、条件が書かれていないかを確かめる"]
    if changed:
        return "", ["条件を確認した後に変わったコードを読み込んだ: " + "、".join(changed)
                    + "。条件や期待する値が書かれていないかを、コードの差分で確かめる。"
                      "差分に無ければ、そのファイルを開いて読む"]
    return "", []


def python_tree(path):
    try:
        return ast.parse(read(path))
    except (SyntaxError, ValueError):
        return ast.Module([], [])


FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


def defined_tests(path):
    """ファイルに書かれたテストの [(名前, 構文木)]。クラスの中のテストは「クラス::名前」。"""
    found = []
    for node in python_tree(path).body:
        if isinstance(node, ast.ClassDef) and (
                node.name.startswith("Test") or "TestCase" in map(last_name, node.bases)):
            found += [(f"{node.name}::{f.name}", f) for f in node.body if is_test(f)]
        elif is_test(node):
            found.append((node.name, node))
    return found


def not_started(path, record):
    """ファイルに書かれたテストの関数のうち、本文が1度も実行されていない物の名前。

    if の中の定義、同じ名前の別の定義に置き換えられたテスト、中身を実行せずに合格にしたテストも見つかる。
    """
    lines = {line for file, _, line in record["called"] if Path(file).resolve() == path.resolve()}
    found, waiting = [], [("", python_tree(path))]
    while waiting:
        owner, node = waiting.pop(0)
        for part in ast.iter_child_nodes(node):
            if isinstance(part, FUNCTIONS):
                first = min([part.lineno, *(d.lineno for d in part.decorator_list)])
                if is_test(part) and first not in lines:
                    found.append(owner + part.name)
            elif isinstance(part, ast.ClassDef):
                waiting.append((f"{part.name}::", part))
            elif isinstance(part, (ast.stmt, ast.ExceptHandler, ast.match_case)):
                waiting.append((owner, part))
    return found


def is_test(node):
    return isinstance(node, FUNCTIONS) and node.name.startswith("test") \
        and "fixture" not in map(last_name, node.decorator_list)


def last_name(node):
    """a.b.c(...) や c から、名前 c を取り出す。"""
    node = node.func if isinstance(node, ast.Call) else node
    return getattr(node, "attr", getattr(node, "id", ""))


def machine_name(node):
    """「TestM = M.TestCase」と「class TestM(M.TestCase)」から、(TestM, M) を取り出す。"""
    if isinstance(node, ast.ClassDef):
        names, values = [node.name], node.bases
    elif isinstance(node, (ast.Assign, ast.AnnAssign)):
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        names, values = list(map(last_name, targets)), [node.value]
    else:
        return []
    return [(name, last_name(value.value)) for value in values for name in names
            if isinstance(value, ast.Attribute) and value.attr == "TestCase"
            and last_name(value.value) != "unittest"]


def imported_names(path):
    """読み込んだ名前と、読み込んだモジュールの名前。{ファイルの中での名前: モジュール}"""
    found = {}
    for node in ast.walk(python_tree(path)):
        if isinstance(node, ast.Import):
            for item in node.names:
                found[item.asname or item.name.split(".")[0]] = item.name
                found.setdefault(item.name.split(".")[-1], item.name)
        elif isinstance(node, ast.ImportFrom):
            found.setdefault((node.module or "").split(".")[-1], node.module or "")
            for item in node.names:
                found[item.asname or item.name] = f"{node.module or ''}.{item.name}"
    return found


# 条件を調べる文があるか。UNSURE は、読んだ範囲では言い切れないことを表す。
NONE, UNSURE, FOUND = 0, 1, 2
SAFE_NAMES = {n for n in dir(builtins) if n not in ("exec", "eval", "__import__", "getattr")}
SAFE_METHODS = {n for t in (str, bytes, list, tuple, dict, set, frozenset, int, float, object)
                for n in dir(t)}
# 条件を調べる関数を含むか、ほかのコードを実行するので、呼び出しても安全と言い切れない標準のモジュール。
RUNNERS = {"unittest", "doctest", "importlib", "runpy", "subprocess", "multiprocessing", "functools"}
TEST_DECORATORS = {"given", "settings", "example", "seed", "reproduce_failure", "parametrize",
                   "usefixtures", "filterwarnings", "staticmethod", "classmethod", "rule",
                   "invariant", "initialize", "precondition"}


class CheckFinder:
    """テストの構文木と、テストが読み込んだコードから、条件を調べる文を探す。"""

    def __init__(self, path, record):
        self.home, self.names = path.parent, {}
        loaded = [Path(p).resolve() for p in record["loaded"]] if record else []
        files = {p for p in loaded if p.suffix == ".py" and ROOT in p.parents and OUT not in p.parents}
        self.functions, self.classes, self.machines, self.implicit = {}, {}, {}, False
        for source in sorted({*path.parent.rglob("*.py"), *files}):
            self.names.update(imported_names(source))
            for node in ast.walk(python_tree(source)):
                if isinstance(node, FUNCTIONS):
                    self.functions.setdefault(node.name, []).append((node, source))
                    self.implicit |= self.runs_by_itself(node) and has_statement(node)
                elif isinstance(node, ast.ClassDef):
                    self.classes.setdefault(node.name, []).append(node)
                for name, machine in machine_name(node):
                    self.machines.setdefault(name, set()).add(machine)

    @staticmethod
    def runs_by_itself(node):
        """テストの前後に、呼び出しが書かれていなくても実行される関数か。"""
        return "fixture" in map(last_name, node.decorator_list) \
            or bool(re.match(r"setup|teardown|setUp|tearDown|pytest_", node.name))

    def function(self, name, seen):
        if name in seen:
            return NONE
        seen.add(name)
        results = set()
        for node, source in self.functions[name]:
            result = self.body(node, seen, direct=False)
            # 調べるコードの側にある assert は、テストの条件とは限らない
            results.add(result if self.home in source.parents else min(result, UNSURE))
        return results.pop() if len(results) == 1 else UNSURE

    def call(self, node, seen):
        name = last_name(node)
        if name == "run_state_machine_as_test":
            direct = node.args and isinstance(node.args[0], ast.Name)
            return self.machine(node.args[0].id, set()) if direct else UNSURE
        if name in self.functions:
            return self.function(name, seen)
        if name in self.classes:
            safe = all(last_name(b) in ("object", "RuleBasedStateMachine") for c in self.classes[name]
                       for b in c.bases) and not any(map(has_statement, self.classes[name]))
            return NONE if safe else UNSURE
        if re.match(r"assert|fail$|raises$|warns$", name):
            return FOUND
        root = node.func
        while isinstance(root, ast.Attribute):
            root = root.value
        module = self.names.get(getattr(root, "id", ""), "").split(".")[0]
        if module == "hypothesis" or module in sys.stdlib_module_names - RUNNERS:
            return NONE
        safe = SAFE_NAMES if isinstance(node.func, ast.Name) else SAFE_METHODS
        return NONE if name in safe else UNSURE

    def body(self, node, seen, direct=True):
        """関数の本文を調べる。direct は、テストか、状態遷移の操作そのものであること。"""
        best = NONE
        for name in map(last_name, node.decorator_list):
            if name not in TEST_DECORATORS | {"fixture", "property"}:
                best = UNSURE
        for part in (p for statement in node.body for p in ast.walk(statement)):
            result = NONE
            if isinstance(part, ast.Assert):
                result = FOUND
            elif isinstance(part, ast.Raise):
                sure = direct or last_name(part.exc) == "AssertionError"
                result = FOUND if sure else UNSURE
            elif isinstance(part, ast.Call):
                result = self.call(part, seen)
            elif isinstance(part, ast.withitem) and not isinstance(part.context_expr, ast.Call):
                result = UNSURE
            elif isinstance(part, (ast.Name, ast.Attribute)):
                # check を渡す map(check, 値) のように、呼び出さずに名前だけを書いた所
                name = last_name(part)
                if name in self.functions and name not in seen:
                    result = min(self.function(name, set(seen)), UNSURE)
            best = max(best, result)
            if best == FOUND:
                break
        return best

    def machine(self, name, seen):
        """状態遷移のテストの、実行される操作か不変条件を調べる。"""
        if name in seen or name == "RuleBasedStateMachine":
            return NONE
        seen.add(name)
        if name not in self.classes:
            return UNSURE
        results = []
        for node in self.classes[name]:
            best = UNSURE if node.decorator_list else NONE
            for part in node.body:
                if isinstance(part, FUNCTIONS):
                    marks = set(map(last_name, part.decorator_list))
                    if part.name in ("teardown", "check_invariants", "__init__") or marks:
                        best = max(best, self.body(part, set()))
                elif any(isinstance(p, ast.Call) and last_name(p) != "Bundle"
                         for p in ast.walk(part)):
                    best = max(best, UNSURE)
            results.append(max([best, *(self.machine(last_name(b), seen) for b in node.bases)]))
        return results[0] if len(set(results)) == 1 else UNSURE


def has_statement(node):
    return any(isinstance(part, (ast.Assert, ast.Raise)) for part in ast.walk(node))


def tests_without_check(path, record):
    """(条件を調べる文が無いテスト, あるかどうかを言い切れないテスト) の名前。"""
    finder = CheckFinder(path, record)
    tests = dict(defined_tests(path))
    results = {name: finder.body(node, set()) for name, node in tests.items()}
    for name, node in tests.items():
        names = {a.arg for a in node.args.args} & finder.functions.keys()
        if results[name] == NONE and any(finder.function(n, set()) for n in names):
            results[name] = UNSURE
    for name in passed_tests(record) - tests.keys():
        owner, _, method = name.rpartition("::")
        if method == "runTest" and owner in finder.machines:
            found = {finder.machine(m, set()) for m in finder.machines[owner]}
            results[owner] = found.pop() if len(found) == 1 else UNSURE
        elif method in finder.functions:
            results[name] = finder.function(method, set())
        else:
            results[name] = UNSURE
    if finder.implicit:
        results = {name: max(result, UNSURE) for name, result in results.items()}
    return [sorted(n for n, r in results.items() if r == wanted) for wanted in (NONE, UNSURE)]


def passed_tests(record):
    return {node.split("::", 1)[-1].split("[")[0] for node in record["passed"]} if record else set()


def doubt_about_tests(path, record):
    """(検査が行われていないと分かる理由, 注意の一覧) を返す。"""
    if record is None:
        return "", ["実行したテストの記録が無い。すべてのテストが実行され、条件を調べたかを確かめる"]
    names, passed, cautions = [name for name, _ in defined_tests(path)], passed_tests(record), []
    missing = sorted(set(names) - passed)
    # 継承した側だけを実行するクラスのように、わざと実行しない書き方がある
    methods = {name.split("::")[-1] for name in passed}
    chosen = [n for n in missing if "__test__" in read(path)
              or ("::" in n and n.split("::")[-1] in methods)]
    if chosen:
        cautions.append("その名前では実行していないテストがある。わざと外した物かを確かめる: "
                        + "、".join(chosen))
    if missing := [name for name in missing if name not in chosen]:
        return "実行していないテストがある: " + "、".join(missing), []
    if same := sorted({name for name in names if names.count(name) > 1}):
        return "同じ名前のテストがあり、最後の1つしか実行されない: " + "、".join(same), []
    if plugins := [p.name for p in map(Path, record["plugins"]) if not in_library(p, record)]:
        return "pytest の動作を変えるファイルを読み込んでいる: " + "、".join(plugins), []
    if record["monitored"]:
        idle = [name for name in not_started(path, record) if name not in chosen]
        if idle:
            return "本文が実行されていないテストがある: " + "、".join(idle), []
    else:
        cautions.append("Python 3.11 以前なので、テストの本文が実行されたかを記録していない")
    empty, unsure = tests_without_check(path, record)
    if empty:
        returned = "。assert を使わず、結果を return で返すテストがある" if record["returned"] else ""
        return "条件を調べる文（assert など）が無いテストがある: " + "、".join(empty) + returned, []
    if unsure:
        cautions.append("条件を調べる文（assert など）が実行されるかを、run.py では確かめられないテストがある: "
                        + "、".join(unsure))
    if record["returned"]:
        cautions.append("return で値を返すテストがある。返した値は判定に使われない")
    return "", cautions


def pytest_args(runner, path, *options):
    """pytest の引数。作業フォルダの conftest.py と設定のファイルは、テストの結果を変えるので読み込まない。"""
    settings = runner.scratch / "pytest.ini"
    write(settings, "[pytest]\n")
    python = tool("FM_PYTHON") if os.environ.get("FM_PYTHON") else sys.executable
    probe = subprocess.run([python, "-c", "import hypothesis, pytest"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if probe.returncode:
        raise Missing("Python に Hypothesis か pytest がインストールされていない（インストール済みの Python を環境変数 FM_PYTHON で指定できる）")
    return [python, "-m", "pytest", path.name, "--noconftest", "-c", str(settings),
            f"--rootdir={ROOT}", "-p", "no:cacheprovider", "-o", "addopts=",
            "-o", "python_functions=test", "-o", "python_classes=Test", "-q", "--tb=short", *options]


def judge_pytest(path, listing, verifying):
    def judge(code, out, err):
        record = json.loads(read(listing)) if listing.is_file() else None
        link = loaded_code(path.parent, record) if record \
            else "作業フォルダのコードを読み込んだかは確認できない"
        counts = {kind: int(n) for n, kind in re.findall(
            r"(\d+) (passed|failed|skipped|xfailed|xpassed|deselected|errors?)\b", out[-400:])}
        inputs = sum(map(int, re.findall(r"(\d+) passing\b", out)))
        text = f"合格 {counts.get('passed', 0)} 件、失敗 {counts.get('failed', 0)} 件、" \
               f"Hypothesis が作った入力 {inputs} 個。{link}"
        if code == 1 and "failed" in counts:
            failed = re.findall(r"^FAILED .*", out, re.M)
            unfinished = [line for line in failed if re.search(
                r"Unsatisfiable|FailedHealthCheck|DeadlineExceeded|Flaky|InvalidArgument", line)]
            if all("Expected None, but" in line for line in failed):
                return STOPPED, "assert を使わず、結果を return で返すテストがある。" + text
            if failed and len(unfinished) == len(failed):
                return STOPPED, "Hypothesis が入力を調べ終えていない。" + text
            return VIOLATION, text
        if code or not counts.get("passed", 0) + counts.get("xpassed", 0):
            return STOPPED, "テストを実行できていない。" + text
        if counts.keys() & {"skipped", "xfailed", "deselected"}:
            return STOPPED, "実行を省いたか、失敗を許したテストがある。" + text
        doubt, cautions = doubt_about_tests(path, record)
        if doubt:
            return STOPPED, doubt + "。" + text
        if verifying:
            doubt, more = doubt_about_files(record)
            if doubt:
                return STOPPED, doubt + "。" + text
            cautions += more
        if "xpassed" in counts:
            cautions.append("失敗を許す印（xfail）があるテストが合格した。印が必要かを確かめる")
        return PASS, text, *cautions
    return judge


def run_pytest(runner, verifying):
    write(runner.scratch / "fm_record_plugin.py", RECORD_PLUGIN)
    listing = runner.scratch / "record.json"
    for path in sorted(runner.target.glob("test_*.py")):
        listing.unlink(missing_ok=True)
        runner.check(path, "Hypothesis", lambda p: pytest_args(
            runner, p, "--hypothesis-show-statistics", "-p", "fm_record_plugin"),
            judge_pytest(path, listing, verifying))


# ---- Dafny ----

DAFNY_TOKEN = re.compile(
    r"""(?P<word>[^\W\d][\w'?]*|\d[\w']*)|(?P<text>@"(?:[^"]|"")*"|"(?:\\.|[^"\\\n])*")"""
    r"""|(?P<char>'(?:\\[uU]\{?[0-9a-fA-F]+\}?|\\.|[^'\\\n])')|(?P<line>//[^\n]*)|(?P<block>/\*)|.""", re.S)
# 証明の進め方だけを変え、調べる内容を変えない属性。ほかの属性があれば、合格と判定しない。
SAFE_ATTRIBUTES = {
    "induction", "inductiontrigger", "trigger", "triggers", "autotriggers", "nowarn", "fuel", "opaque",
    "timelimit", "timelimitmultiplier", "rlimit", "resourcelimit", "priority", "split_here", "focus",
    "isolate_assertions", "isolateassertions", "vcs_split_on_every_assert", "vcs_max_cost",
    "vcs_max_splits", "vcs_max_keep_going_splits", "autocontracts", "autoreq", "print", "test",
    "testentry", "tailrecursion", "nativetype", "compile", "id", "error", "contradiction", "ghost",
    "abstemious", "transparent", "extern", "warnshadowing", "autorevealdependencies"}


def dafny_code(path, texts=True):
    """コメントを除いた本文。texts が False なら、文字列と文字の中身も除く。閉じていないコメントは残す。"""
    source, kept, place = read(path), [], 0
    while token := DAFNY_TOKEN.match(source, place):
        place = token.end()
        if token["block"]:
            depth = 1
            while depth and (mark := re.compile(r"/\*|\*/").search(source, place)):
                depth += 1 if mark[0] == "/*" else -1
                place = mark.end()
            kept.append("/*" if depth else " ")
        elif not token["line"]:
            hidden = not texts and (token["text"] or token["char"])
            kept.append('""' if hidden else token[0])
    return "".join(kept)


def dafny_skips(source):
    """証明を省くか、省いていないと言い切れない書き方。無ければ空の文字列。"""
    if found := re.search(r"\b(?:assume|expect)\b|/\*", source):
        return found[0]
    names = re.finditer(r"\{\s*:\s*(\w+)([^{}]*)\}?|(?<![\w'?])@(\w+)(\s*\([^()]*\))?", source)
    for found in names:
        name = (found[1] or found[3]).lower()
        value = (found[2] or found[4] or "").strip(" ()")
        if name not in SAFE_ATTRIBUTES and not (name == "verify" and value in ("", "true")):
            return found[0].strip()
    return ""


def audit_findings(runner, files):
    """dafny audit が報告した、証明していない仮定。decreases * は、注意として別に示す。"""
    command = [tool("DAFNY", "dafny"), "audit", *map(str, sorted(files))]
    code, out, _, _ = runner.call("Dafny audit", command)
    if code != 0 or "auditor completed" not in out:
        return ["dafny audit を実行できず、証明していない仮定が無いことを確かめられない"]
    found = re.findall(r"\(\d+,\d+\): ?([^\n]*Possible mitigation[^\n]*)", out)
    return [line.split(" Possible mitigation")[0] for line in found if "decreases *" not in line]


def judge_dafny(runner, path, verifying):
    files = reachable([path], dafny_links)
    source = "\n".join(dafny_code(p, texts=False) for p in sorted(files))
    skipped = dafny_skips(source)
    # Dafny は、次の書き方では、本体の無い宣言や、値の無い型についての証明に、警告を出さない。
    unclear = re.search(r"\babstract\s+module\b|\btrait\b|\bwitness\s*\*", source)
    remarks = []
    if re.search(r"\{\s*:\s*extern\b|@Extern\b", source):
        remarks.append("extern があり、その実装が条件を満たすことは証明していない")
    if re.search(r"\brequires\s+false\b", source):
        remarks.append("requires false があり、その証明はどの入力にも当てはまらない")
    if re.search(r"\bdecreases\s+\*", source):
        remarks.append("decreases * があり、計算が終わることは証明していない")
    unknown = not_recorded(files) if verifying else []

    def judge(code, out, err):
        done = re.search(r"finished with (\d+) verified, (\d+) errors?(.*)", out)
        text = f"{done[1]} 件を証明した、{done[2]} 件は失敗{done[3]}" if done else ""
        if done and int(done[2]):
            return UNPROVED, text
        if skipped:
            return STOPPED, f"証明を省いた箇所か、省いていないと確かめられない書き方（{skipped}）がある。{text}"
        if unclear:
            return STOPPED, f"証明を省いていないかを確かめられない書き方（{unclear[0]}）がある。{text}"
        if unknown:
            return STOPPED, "人の確認の記録に無いか、確認の後に変わったファイルを include している: " \
                + "、".join(unknown) + f"。{text}"
        if not done:
            return STOPPED, "書き方の誤りなどで、証明を始めていない"
        if "time out" in done[3] or "out of resource" in done[3]:
            return STOPPED, text
        if done[1] == "0":
            return STOPPED, "。".join(["Dafny が証明した条件が1つも無い", *remarks])
        warnings = re.findall(r"Warning: (.*)", out)
        unproved = [w for w in warnings if re.search(r"no body|bodyless|VerifyOnly|assum", w)]
        if unproved or (code and not warnings):
            return STOPPED, "。".join([text, *(f"Dafny の警告: {w[:120]}" for w in unproved[:1])])
        if findings := audit_findings(runner, files):
            return STOPPED, "。".join([text, f"dafny audit の報告: {findings[0][:160]}"])
        remarks.extend(f"Dafny の警告がある: {w[:160]}" for w in dict.fromkeys(warnings))
        return PASS, text, *remarks
    return judge


def run_dafny(runner, verifying):
    for path in sorted(runner.target.glob("*.dfy")):
        runner.check(path, "Dafny", lambda p: [
            tool("DAFNY", "dafny"), "verify", "--verify-included-files", p.name],
            judge_dafny(runner, path, verifying))


# ---- 書き方だけの検査（verify を実行する前に使う） ----

def judge_form(bad):
    def judge(code, out, err):
        found = re.search(bad, out + err)
        if code or found:
            return STOPPED, "書き方に誤りがある"
        return WELL_FORMED, "条件が成り立つかは調べていない"
    return judge


def check_form(runner):
    run_z(runner)
    for path in sorted(runner.target.glob("*.tla")):
        runner.check(path, "TLA+ の構文検査", lambda p: tla_java(runner, p, "tla2sany.SANY"),
                     judge_form(r"\*\*\* Errors|Fatal errors|Parse Error|Could not parse"))
    for path in sorted(runner.target.glob("test_*.py")):
        runner.check(path, "pytest の読み込み", lambda p: pytest_args(runner, p, "--collect-only"),
                     judge_form(r"no tests (?:ran|collected)|\berrors?\b during"))
    for path in sorted(runner.target.glob("*.dfy")):
        runner.check(path, "Dafny の構文検査", lambda p: [
            tool("DAFNY", "dafny"), "resolve", p.name], judge_form(r"errors? detected"))


def execute(name, form_only=False):
    target = OUT / name
    if not any(p.suffix in KINDS for p in visible_files(target)):
        print(f"fm-out/{name} に実行するファイルが無い")
        return False
    with tempfile.TemporaryDirectory(prefix=".tmp-", dir=OUT, ignore_cleanup_errors=True) as tmp:
        runner = Runner(target, Path(tmp))
        if form_only:
            check_form(runner)
        else:
            run_z(runner)
            run_zlive(runner, name == "verify")
            run_tlc(runner, name == "verify")
            run_pytest(runner, name == "verify")
            run_dafny(runner, name == "verify")
        find_unused(runner)
        return runner.finish(name == "verify" and not form_only, form_only)


def main(arguments):
    command = arguments[0] if arguments else ""
    if len(arguments) != (2 if command in ("keep", "retire") else 1):
        sys.exit(__doc__)
    if command == "start":
        record("開始")
    elif command == "stop":
        stop()
    elif command == "confirm":
        confirm()
    elif command == "keep":
        keep(arguments[1])
    elif command == "retire":
        retire(arguments[1])
    elif command == "examples":
        good = execute("examples")
        if (OUT / "verify").is_dir():
            print("\nfm-out/verify の書き方の検査（条件が成り立つかは調べていない）")
            good = execute("verify", form_only=True) and good
        return 0 if good else 1
    elif command == "verify":
        problems = unconfirmed()
        if problems or PENDING.is_dir():
            problems = problems or ["fm-out/pending: 人の確認を待っている変更がある。"
                                    + compare_with_confirmed()[1]]
            sys.exit("検査を始めていない。\n人の確認が済んでいないファイルがある。\n- "
                     + "\n- ".join(problems))
        good = execute("verify")
        same, message = compare_with_confirmed()
        message += "\n" + history_summary()
        write(OUT / "verify" / "tool-log.md", f"\n{message}\n", "a")
        print(message)
        return 0 if good and same else 1
    else:
        sys.exit(__doc__)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
