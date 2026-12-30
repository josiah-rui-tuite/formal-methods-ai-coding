"""変更の前と後の検査のファイルを比較し、保存した検査を実行し、結果を表にする。

使い方（before は変更の前、after は変更の後のファイルが入ったフォルダ）:
    python check_change.py compare before after  検査のファイルの変更を調べて、changes.md に書く
    python check_change.py report before after   change-report.md に、すべての変更の説明があるかを調べる
    python check_change.py run after             保存した検査を実行して、check-result.md に書く
    python check_change.py same after            検査した後に、ファイルが変わっていないかを調べる

check-list.txt に、保存した検査の一覧を書いて、コードと一緒に保存しておく。
フォルダの名前を書くと、その中のすべてのファイルを表す。
一覧のコマンドに書かれたプログラムと、conftest.py などのテストの設定のファイルは、一覧に無くても、
検査のファイルとして調べる。
requirements.md は、現在のフォルダに保存しておく。
変更の意味や、条件が弱くなったかどうかは、このプログラムでは分からない。
人が changes.md と change-report.md を読んで判断する。
環境変数 DAFNY に Dafny.exe の場所を設定していれば、一覧の dafny は、その場所の Dafny で実行する。
終了コードは、人が確認する所が無ければ 0、あれば 1、調べることができなければ 2 である。
"""

import difflib
import hashlib
import os
import posixpath
import re
import shlex
import subprocess
import sys
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path
from typing import Any

CHANGES, REPORT, RESULT, LIST = "changes.md", "change-report.md", "check-result.md", "check-list.txt"
IGNORED_FOLDERS = {".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", ".hypothesis", "states"}
IGNORED_FILES = {".git", CHANGES, REPORT, RESULT, "record.md", "result.md"}
# 第8章のスキルが、検証のたびに fm-out に書き直す結果のファイル。条件や検査は書かれていない
OUTPUTS = re.compile(r"(?:^|/)fm-out/(?:verify/tool-log[^/]*\.(?:md|txt)|condition-diff\.md)$")
# テストの動きを変えることがある設定のファイル。どのフォルダにあっても、検査のファイルとして調べる
SETTINGS = {"conftest.py", "pytest.ini", ".pytest.ini", "pyproject.toml", "tox.ini", "setup.cfg"}
RELATIONS = ("直接動かす", "照合が必要")
ITEMS = ("種類", "意味の違い", "条件の強さ", "違いが分かる例", "理由になる要件の文", "承認する人")
NO_REASON = "見つからない"


class CannotCheck(Exception):
    """調べることができない理由を、人に知らせるための例外。"""


def clean(name: str) -> str:
    """パスの書き方をそろえる。大文字と小文字は区別しない。"""
    path = posixpath.normpath(name.strip().replace("\\", "/")).casefold()
    if path == ".." or path.startswith(("../", "/")) or ":" in path:
        raise CannotCheck(f"{LIST} の「{name}」は、コードのフォルダの中のファイルではない")
    return path


def covers(names: set[str], path: str) -> bool:
    """path が、一覧に書かれたファイルか、一覧に書かれたフォルダの中のファイルであるか。"""
    path = path.casefold()
    return any(name in (".", path) or path.startswith(name + "/") for name in names)


def split_command(text: str) -> list[str]:
    """コマンドを空白で分ける。TLC は、Windows では \\ で区切ったパスだけを読むので、\\ を変えずに渡す。"""
    words = shlex.shlex(text, posix=True, punctuation_chars=False)
    words.whitespace_split, words.commenters, words.escape = True, "", ""
    return list(words)


def files_in_command(folder: Path, words: list[str]) -> tuple[list[str], list[str]]:
    """コマンドに書かれたファイルを、コードのフォルダの中の物と、外の物（java.exe などのツール）に分ける。"""
    inside, outside = [], []
    for part in dict.fromkeys(part for word in words for part in (word, *re.split("[;=]", word)) if part):
        path = (folder / part).resolve()
        if path.is_relative_to(folder.resolve()):
            inside += [path.relative_to(folder.resolve()).as_posix()] if path.is_file() else []
        elif path.exists() or (re.search(r"[\\/]", part) and path.suffix and not re.search("[;=]", part)):
            outside.append(part)  # 見つからないファイルも、外にあると書かれていれば知らせる
    return inside, outside


def is_tool(name: str) -> bool:
    """java.exe や tla2tools.jar のようなツールか。それ以外の外のファイルは、検査の内容を決める物として扱う。"""
    return Path(name).suffix.casefold() in (".exe", ".jar")


def outside_of(checks: Iterable[dict[str, Any]]) -> list[str]:
    return list(dict.fromkeys(name for check in checks for name in check["tools"]))


def read_list(folder: Path) -> list[dict[str, Any]]:
    """check-list.txt を読む。無ければ、空の一覧を返す。"""
    if not folder.is_dir():
        raise CannotCheck(f"フォルダ {folder} が無い")
    if not (folder / LIST).is_file():
        return []
    checks = []
    for number, line in enumerate((folder / LIST).read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        cells = [cell.strip() for cell in line.split("|")]
        if len(cells) != 4 or not all(cells) or cells[3] not in RELATIONS:
            raise CannotCheck(f"{folder} の {LIST} の{number}行目を読み取ることができない: {line}")
        names = [[name.strip() for name in cell.split(",") if name.strip()] for cell in (cells[0], cells[2])]
        words = split_command(cells[1])
        programs, tools = files_in_command(folder, words)
        checks.append({"files": names[0], "command": words, "targets": names[1], "relation": cells[3],
                       "programs": programs, "tools": tools})
    if not checks:
        raise CannotCheck(f"{folder} の {LIST} に、検査が1つも書かれていない")
    return checks


def names_of(lists: list[list[dict[str, Any]]], *keys: str) -> set[str]:
    return {clean(name) for checks in lists for check in checks for key in keys for name in check[key]}


def files_in(folder: Path, listed: set[str]) -> tuple[dict[str, bytes], dict[str, bytes], set[str]]:
    """調べるファイル、調べないファイル、調べないフォルダ。一覧に書かれた物は、必ず調べる。改行の違いは無視する。"""
    found: dict[str, bytes] = {}
    skipped: dict[str, bytes] = {}
    closed: set[str] = set()
    for place, folders, names in os.walk(folder):
        here = Path(place).relative_to(folder)
        for name in list(folders):
            path = (here / name).as_posix()
            low = path.casefold()
            if name in IGNORED_FOLDERS and not any(item == low or item.startswith(low + "/") for item in listed):
                folders.remove(name)
                closed.add(path)
        inside = any(part in IGNORED_FOLDERS for part in here.parts)  # 一覧に書かれた物があるので開いたフォルダ
        for name in names:
            path = (here / name).as_posix()
            named = path.casefold() in listed
            if name == ".git" or (name.endswith(".pyc") and not named):
                continue
            result = name in IGNORED_FILES or OUTPUTS.search(path)
            hidden = (result and not named) or (inside and not covers(listed, path))
            (skipped if hidden else found)[path] = Path(place, name).read_bytes().replace(b"\r\n", b"\n")
    return found, skipped, closed


def require(names: set[str], files: Iterable[str], where: str) -> None:
    """一覧に書かれた名前のファイルが無ければ、調べることができない理由を示して処理を終える。"""
    existing = list(files)
    missing = [name for name in sorted(names) if not any(covers({name}, path) for path in existing)]
    if missing:
        raise CannotCheck(f"{LIST} に書かれた {'、'.join(missing)} が、{where}無い")


def lines_of(data: bytes | None) -> list[str]:
    if data is None:
        return []
    try:
        return data.decode("utf-8-sig").splitlines()
    except UnicodeDecodeError:
        return [f"（文字として読むことができない。内容のハッシュ値 {hashlib.sha256(data).hexdigest()[:12]}）"]


def compare(before: Path, after: Path) -> dict[str, Any]:
    """検査のファイルの変更を、1か所ずつ取り出す。"""
    lists = [checks for checks in (read_list(before), read_list(after)) if checks]
    if not lists:
        raise CannotCheck(f"{before} にも {after} にも {LIST} が無い")
    # 変更で一覧から外されたファイルも見落とさないように、前と後の両方の一覧を使う
    checks, targets = names_of(lists, "files", "programs") | {LIST}, names_of(lists, "targets")
    (old, old_skipped, old_closed), (new, new_skipped, new_closed) = (
        files_in(folder, checks | targets) for folder in (before, after))
    require(checks | targets, old.keys() | new.keys(), f"{before} にも {after} にも")
    unread = [name for name in sorted(old_skipped.keys() | new_skipped.keys())
              if old_skipped.get(name) != new_skipped.get(name)]
    rows: list[tuple[str, str, str]] = []
    changes: list[dict[str, Any]] = []
    others = 0
    for name in sorted(old.keys() | new.keys()):
        kind = "検査の対象のコード" if covers(targets, name) else "一覧に無いファイル"
        if covers(checks, name) or posixpath.basename(name).casefold() in SETTINGS:
            kind = "検査のファイル"
        if old.get(name) == new.get(name):
            state = "変更なし"
        else:
            state = "追加" if name not in old else "削除" if name not in new else "変更あり"
            if kind == "検査のファイル":
                first = len(changes) + 1
                left, right = lines_of(old.get(name)), lines_of(new.get(name))
                matcher = difflib.SequenceMatcher(None, left, right, autojunk=False)
                for tag, a, b, c, d in matcher.get_opcodes():
                    if tag != "equal":
                        changes.append({"file": name, "state": state, "before": left[a:b], "after": right[c:d],
                                        "at": (a + 1, c + 1)})
                if len(changes) < first:  # 空のファイルの追加と削除、最後の改行だけの違い
                    changes.append({"file": name, "state": state, "before": left, "after": right, "at": (1, 1)})
                state += f"（変更{first}" + (f"から変更{len(changes)}まで）" if len(changes) > first else "）")
        if state == "変更なし" and kind == "一覧に無いファイル":
            others += 1  # コードの全体を比較しても、表が長くならないように省く
        else:
            rows.append((name, kind, state))
    return {"rows": rows, "changes": changes, "others": others, "unread": unread,
            "outside": outside_of(check for one in lists for check in one),
            "closed": sorted(old_closed | new_closed)}


def block(title: str, lines: list[str], at: int) -> list[str]:
    if not lines:
        return [f"{title}: 無し", ""]
    return [f"{title}（{at}行目から）:", "", *fenced(lines), ""]


def fenced(lines: list[str]) -> list[str]:
    """行を囲む。囲む記号は、中の行にある記号より長くする。"""
    longest = max((len(run) for line in lines for run in re.findall("~+", line)), default=0)
    mark = "~" * max(3, longest + 1)
    return [mark + "text", *lines, mark]


def outside_line(names: list[str]) -> list[str]:
    return [f"- 調べていない、コードのフォルダの外のファイル: {'、'.join(names)}"] if names else []


def write_changes(before: Path, after: Path) -> int:
    result = compare(before, after)
    rows, changes = result["rows"], result["changes"]
    changed = {kind: [name for name, k, state in rows if k == kind and state != "変更なし"]
               for kind in ("検査の対象のコード", "一覧に無いファイル")}
    unknown = [name for name in result["outside"] if not is_tool(name)]
    out = ["# 検査のファイルの変更", "", f"変更の前は {before}、変更の後は {after} のフォルダである。", "",
           "## まとめ", "",
           f"- 検査のファイルの変更: {f'{len(changes)}か所ある' if changes else '無し'}",
           *(f"- {kind}の変更: {'、'.join(names) or '無し'}" for kind, names in changed.items()),
           *([f"- 調べていないファイルの変更: {'、'.join(result['unread'])}"] if result["unread"] else []),
           *outside_line(result["outside"]),
           *([f"- 確認が必要: {'、'.join(unknown)} は、コードのフォルダの外にあるので、変わったかどうかを調べていない"]
             if unknown else []),
           *([f"- 調べていないフォルダ: {'、'.join(result['closed'])}"] if result["closed"] else []), "",
           "## ファイルごとの結果", "", "| ファイル | 区分 | 変更 |", "|---|---|---|",
           *(f"| {name} | {kind} | {state} |" for name, kind, state in rows), "",
           *([f"一覧に無いファイルのうち、変更の無い{result['others']}個は省いた。", ""] if result["others"] else [])]
    for number, change in enumerate(changes, 1):
        out += [f"## 変更{number}: {change['file']}（{change['state']}）", "",
                *block("変更の前", change["before"], change["at"][0]),
                *block("変更の後", change["after"], change["at"][1])]
    save(CHANGES, out)
    return 1 if changes or changed["一覧に無いファイル"] or result["unread"] or unknown else 0


def squeeze(text: str) -> str:
    return re.sub(r"\s", "", text)


def read_report(text: str) -> tuple[dict[int, dict[str, Any]], list[int]]:
    """説明を、変更の番号ごとに分ける。囲まれた行は、見出しや項目として読まない。"""
    parts: dict[int, dict[str, Any]] = {}
    twice: list[int] = []
    part: dict[str, Any] = {"title": "", "text": [], "blocks": []}
    mark = ""
    for line in text.split("\n"):
        if mark:
            if line.rstrip() == mark:
                mark = ""
            else:
                part["blocks"][-1].append(line)
        elif opened := re.fullmatch(r"(~{3,})text\s*", line):
            mark = opened[1]
            part["blocks"].append([])
        elif line.startswith("## "):
            part = {"title": line, "text": [], "blocks": []}
            if heading := re.match(r"## 変更(\d+)(?!\d)", line):
                twice += [int(heading[1])] if int(heading[1]) in parts else []
                parts[int(heading[1])] = part
        else:
            part["text"].append(line)
    return parts, twice


def check_report(before: Path, after: Path) -> int:
    """AI が書いた説明に、書き漏らした変更と、要求仕様書に無い文が無いかを調べる。"""
    changes = compare(before, after)["changes"]
    for name in (REPORT, "requirements.md"):
        if not Path(name).is_file():
            raise CannotCheck(f"{name} が無い")
    text = Path(REPORT).read_text(encoding="utf-8-sig")
    requirements = squeeze(Path("requirements.md").read_text(encoding="utf-8-sig"))
    parts, twice = read_report(text)
    problems = [f"変更{number} は、changes.md に無い" for number in parts if not 1 <= number <= len(changes)]
    problems += [f"変更{number} の説明が2つ以上ある" for number in twice]
    for number, change in enumerate(changes, 1):
        if number not in parts:
            problems.append(f"変更{number}（{change['file']}）の説明が無い")
            continue
        body = "\n".join(parts[number]["text"])
        actual = [lines for lines in (change["before"], change["after"]) if lines]
        if change["file"] not in parts[number]["title"] or parts[number]["blocks"] != actual:
            problems.append(f"変更{number} に写した前と後の行が、実際の変更と違う")
        for item in ITEMS:
            if not re.search(rf"^- {item}: *\S", body, re.M):
                problems.append(f"変更{number} に「{item}」が無い")
        reason = re.search(r"^- 理由になる要件の文: *(.*)$", body, re.M)
        if reason and not reason[1].startswith(NO_REASON):
            quotes = re.findall(r"「(.+?)」(?=「|$|。|、)", reason[1])
            if not quotes or any(squeeze(quote) not in requirements for quote in quotes):
                problems.append(f"変更{number} の「理由になる要件の文」が、requirements.md に無い")
    for problem in problems:
        print(f"- 確認が必要: {problem}")
    print(f"{len(changes)}か所の変更のうち、{sum(n in parts for n in range(1, len(changes) + 1))}か所に説明がある。"
          + ("change-report.md に修正が必要な所がある。" if problems else "写した行は、どれも実際の変更と同じである。"))
    return 1 if problems else 0


def fingerprint(files: dict[str, bytes]) -> dict[str, str]:
    return {name: hashlib.sha256(data).hexdigest()[:16] for name, data in files.items()}


def files_to_check(folder: Path) -> tuple[list[dict[str, Any]], dict[str, bytes]]:
    checks = read_list(folder)
    if not checks:
        raise CannotCheck(f"{folder} に {LIST} が無い")
    listed = names_of([checks], "files", "programs", "targets")
    files = files_in(folder, listed)[0]
    require(listed, files, f"{folder} に")
    return checks, files


def doubt(command: list[str], output: list[str]) -> str:
    """終了コードは 0 でも、合格として扱うことができない理由。無ければ空の文字列を返す。"""
    text, names = "\n".join(output), {Path(word).stem.casefold() for word in command}
    if "pytest" in names:
        if re.search(r"\b[1-9]\d* (skipped|deselected|xfailed|xpassed)\b", text):
            return "実行していないテストか、不合格を許容する指定（xfail）のテストがある"
        if not re.search(r"\b[1-9]\d* passed\b", text):
            return "合格したテストの数が表示されていない"
    if "dafny" in names and not re.search(r"\b[1-9]\d* verified, 0 errors", text):
        return "証明に成功した関数の数が表示されていない"
    return ""


def run(folder: Path) -> int:
    checks, files = files_to_check(folder)
    rows, passed, details = [], 0, []
    for check in checks:
        command = list(check["command"])
        programs = {"python": sys.executable, "dafny": os.environ.get("DAFNY", "dafny")}
        command[0] = programs.get(command[0], command[0])
        try:
            done = subprocess.run(command, cwd=folder, capture_output=True, text=True, encoding="utf-8",
                                  errors="replace", timeout=1800,
                                  env={**os.environ, "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"})
            output = [line.rstrip() for line in (done.stdout + done.stderr).splitlines() if line.strip()]
            output = output or ["（表示なし）"]
            reason = doubt(check["command"], output)
            if "pytest" in command and done.returncode > 1:  # pytest は、テストの不合格なら 1 を返す
                state = "実行できない"
            elif done.returncode:
                state = "不合格"
            elif reason:
                state = f"確認が必要（{reason}）"
            else:
                state, passed = "合格", passed + 1
        except FileNotFoundError:
            state, output = "実行できない", [f"{check['command'][0]} が見つからない"]
        except subprocess.TimeoutExpired:
            state, output = "実行できない", ["30分以内に終わらなかった"]
        last = output[-1].replace("|", "\\|")
        cells = ("、".join(check["files"]), "、".join(check["targets"]), check["relation"], state, last)
        rows.append(f"| {' | '.join(cells)} |")
        if state != "合格":
            details += [f"## {'、'.join(check['files'])} の表示の終わりの部分", "", *fenced(output[-15:]), ""]
    changed = fingerprint(files_to_check(folder)[1]) != fingerprint(files)
    save(RESULT, ["# 保存した検査の結果", "", f"- 検査したフォルダ: {folder}",
                  f"- 検査した日時: {datetime.now():%Y-%m-%d %H:%M}",
                  f"- まとめ: {len(checks)}件のうち、{passed}件が合格した",
                  *outside_line(outside_of(checks)),
                  *(["- 確認が必要: 検査を実行している間に、ファイルが変わった"] if changed else []), "",
                  "| 検査のファイル | 検査の対象のコード | 対象のコードとの関係 | 結果 | 表示の最後の行 |",
                  "|---|---|---|---|---|", *rows, "",
                  *details, "## 検査したファイル", "", "| ファイル | 内容のハッシュ値 |", "|---|---|",
                  *(f"| {name} | {value} |" for name, value in fingerprint(files).items())])
    return 0 if passed == len(checks) and not changed else 1


def same(folder: Path) -> int:
    if not Path(RESULT).is_file():
        raise CannotCheck(f"{RESULT} が無い。先に run を実行する")
    text = Path(RESULT).read_text(encoding="utf-8")
    old = dict(re.findall(r"^\| (.+?) \| ([0-9a-f]{16}) \|$", text, re.M))
    new = fingerprint(files_to_check(folder)[1])
    different = [name for name in sorted(old.keys() | new.keys()) if old.get(name) != new.get(name)]
    for name in different:
        what = "追加された" if name not in old else "削除された" if name not in new else "変わった"
        print(f"- {name}: 検査した後に{what}")
    print("検査した時と違うファイルがある。検査をやり直す。" if different
          else "すべてのファイルが、検査した時と同じである。")
    return 1 if different else 0


def save(name: str, lines: list[str]) -> None:
    text = "\n".join(lines).rstrip() + "\n"
    Path(name).write_text(text, encoding="utf-8", newline="\n")
    print(text)


def main(arguments: list[str]) -> int:
    pairs, singles = {"compare": write_changes, "report": check_report}, {"run": run, "same": same}
    folders = [Path(name) for name in arguments[1:]]
    if not arguments or len(folders) != (2 if arguments[0] in pairs else 1 if arguments[0] in singles else -1):
        print(__doc__)
        return 2
    try:
        return pairs[arguments[0]](*folders) if arguments[0] in pairs else singles[arguments[0]](folders[0])
    except CannotCheck as reason:
        print(f"調べることができなかった: {reason}")
        return 2


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    sys.exit(main(sys.argv[1:]))
