"""#51: every checkbox of the frontend is ours (frontend/src/components/ui/checkbox.tsx), none is
the browser's. A Python test, not a lint rule: it runs in the pre-commit hook on every machine,
also where Node is missing and oxlint does not run."""

import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "frontend" / "src"
OWN = SRC / "components" / "ui" / "checkbox.tsx"
# type="checkbox", type = {'checkbox'}, type={multiple ? "checkbox" : "radio"}, also over lines
NATIVE = re.compile(r"""\btype\s*=\s*(?:\{[^}]*?)?["'`]checkbox["'`]""")
# Choices (components/form.tsx): pills with a native input under them (sr-only). Its radios need
# the native input, its checkboxes share it; the pill is what is seen, so it stays.
# Named by the text the pattern finds there, so a second native checkbox in form.tsx still counts.
EXEMPT = {("components/form.tsx", 'type={multiple ? "checkbox"')}


def native_checkboxes(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    where = path.relative_to(SRC).as_posix()
    return [
        f"{where}:{text.count(chr(10), 0, found.start()) + 1}"
        for found in NATIVE.finditer(text)
        if (where, found[0]) not in EXEMPT
    ]


def test_51_no_native_checkbox_in_the_frontend():
    found = [
        hit
        for path in sorted(SRC.rglob("*.[jt]s*"))
        if path != OWN
        for hit in native_checkboxes(path)
    ]
    assert not found, f"Use Checkbox from components/ui/checkbox.tsx: {found}"


def test_51_the_check_finds_a_native_checkbox():
    assert NATIVE.search('<input type="checkbox" checked />')
    assert NATIVE.search("<input type = {'checkbox'} />")
    assert NATIVE.search('<input type={multiple ? "checkbox" : "radio"} />')
    assert NATIVE.search('<input\n  type={\n    on ? "checkbox" : "radio"\n  }\n/>')
    assert not NATIVE.search('<Checkbox checked={x} role="checkbox" />')
    assert not NATIVE.search('<input type="radio" aria-label="checkbox" />')
