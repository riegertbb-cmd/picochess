# Copyright (C) 2026 riegertbb-cmd and PicoChess contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program. If not, see <http://www.gnu.org/licenses/>.

"""Run mypy and fail on messages that are not known yet.

    tox -e static                report new messages only
    tox -e static -- --update    accept the messages of this run as known, and show the new ones

The known messages are kept without line numbers, which change with every edit. A message
that occurs more often than the list has it is new.
"""

import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KNOWN = Path(__file__).resolve().with_name("known-type-errors.txt")
MYPY = [sys.executable, "-m", "mypy", "--explicit-package-bases", "--install-types", "--non-interactive"]
MYPY += ["--no-pretty", "--no-color-output", "--hide-error-context", "--hide-column-numbers", "."]
ERROR = re.compile(r"^(?P<file>.+?\.pyi?):\d+: (?P<message>error: .*)$")
SUMMARY = re.compile(r"^(?:Found (?P<count>\d+) errors? in |Success: )", re.MULTILINE)


def errors(output: str) -> list[tuple[str, str]]:
    """Return each error as the text for the list, without its line number, and the line of mypy."""
    found = []
    for line in output.splitlines():
        match = ERROR.match(line)
        if match:
            found.append((f"{match['file']}: {match['message']}", line))
    return found


def complete(output: str, code: int) -> bool:
    """Tell whether mypy checked everything and each error it counted was understood."""
    summary = SUMMARY.search(output)
    return code in (0, 1) and summary is not None and int(summary["count"] or 0) == len(errors(output))


def read_known(path: Path) -> Counter:
    """Return the known messages and how often each may occur."""
    lines = path.read_text(encoding="utf-8").splitlines()
    return Counter(line for line in lines if line and not line.startswith("#"))


def write_known(path: Path, found: list[tuple[str, str]]) -> None:
    """Replace the messages of the list; its comments stay."""
    comments = [line for line in path.read_text(encoding="utf-8").splitlines() if line.startswith("#")]
    path.write_text("\n".join(comments + sorted(key for key, _ in found)) + "\n", encoding="utf-8")


def compare(found: list[tuple[str, str]], known: Counter) -> tuple[list[str], list[str]]:
    """Return the lines of mypy that are new, and the known messages that are gone."""
    count = Counter(key for key, _ in found)
    new = [line for key, line in found if count[key] > known[key]]
    return new, sorted((known - count).elements())


def main(arguments: list[str]) -> int:
    if arguments not in ([], ["--update"]):
        print(__doc__)
        return 2
    result = subprocess.run(MYPY, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, check=False)
    if not complete(result.stdout, result.returncode):
        print(result.stdout)
        print("mypy did not finish, nothing was compared.")
        return 2
    found = errors(result.stdout)
    new, gone = compare(found, read_known(KNOWN))
    if arguments:
        write_known(KNOWN, found)
        for message in gone:
            print(f"taken off the list: {message}")
        for line in new:
            print(f"accepted as known: {line}")
        print(f"{len(found)} messages are known now.")
        return 0
    for message in gone:
        print(f"no longer reported, take it off the list with --update: {message}")
    for line in new:
        print(line)
    print(f"{len(found)} messages, {len(new)} to look at.")
    return 1 if new else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
