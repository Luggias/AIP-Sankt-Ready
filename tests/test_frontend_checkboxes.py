"""#51: every checkbox of the frontend is ours (frontend/src/components/ui/checkbox.tsx), none is
the browser's. A Python test, not a lint rule: it runs in the pre-commit hook on every machine,
also where Node is missing and oxlint does not run."""

import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "frontend" / "src"
OWN = SRC / "components" / "ui" / "checkbox.tsx"
# type="checkbox", type='checkbox', type={"checkbox"}, also with spaces around "="
NATIVE = re.compile(r"""type\s*=\s*\{?\s*["'`]checkbox["'`]""")


def test_51_no_native_checkbox_in_the_frontend():
    found = [
        f"{path.relative_to(SRC)}:{number}"
        for path in sorted(SRC.rglob("*.[jt]s*"))
        if path != OWN
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if NATIVE.search(line)
    ]
    assert not found, f"Use Checkbox from components/ui/checkbox.tsx: {found}"


def test_51_the_check_finds_a_native_checkbox():
    assert NATIVE.search('<input type="checkbox" checked />')
    assert NATIVE.search("<input type = {'checkbox'} />")
    assert not NATIVE.search('<Checkbox checked={x} role="checkbox" />')
