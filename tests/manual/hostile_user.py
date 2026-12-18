"""A hostile user, played by Qwen4, clicks through Sankt Ready in a real browser (Playwright).

System test from the presentation of 14.12.2026 (slide 7): a language model that behaves like a
hostile student finds bugs and open gaps that no scripted test looks for. The first script was
lost; this one was rebuilt on 18.12.2026 (docs/ai-log/thierry.md). Not part of the test suite.

Each step, the script shows the model the page as text: address, title, visible text and a
numbered list of the controls. The model answers with one action as JSON (click, type, select,
open a path of the app, back, note a finding, stop). The script carries it out and tells the
model what happened. Every answer of the app with status 500 or more, every error in the
browser's console and every alert() is a finding of its own, whatever the model makes of it.

The model never sees a password: the script logs in with the form (LOGIN_EMAIL, LOGIN_PASSWORD),
or you log in by hand in the opened browser (--login manual), or the model starts logged out
(--login none). The browser reaches the app and nothing else: requests to any other origin are
blocked before they are sent, no other host name resolves (redirects, new tabs, workers), and the
pages get nothing that neither of the two would see (NO_BYPASS_JS), e.g. no WebRTC. So the video
call cannot be tested here.

Model: any server with OpenAI's chat API, e.g. Qwen4 locally with Ollama or LM Studio.

    export QWEN_BASE_URL=http://localhost:11434/v1 QWEN_MODEL=<name of Qwen4 there> QWEN_API_KEY=x
    export LOGIN_EMAIL="first.last+h1@student.unisg.ch"
    read -s "LOGIN_PASSWORD?Password of the test account: "; export LOGIN_PASSWORD   # zsh
    uv run --with playwright==1.66.0 python tests/manual/hostile_user.py \\
        --base-url http://localhost:5173 --steps 40

Against sanktready.ch only with --production, and then the run can only read: once logged in, the
script blocks every request that is not a GET or HEAD, and every WebSocket of a page (not of its
workers; the app has none), whatever the model wants. Real students use it; a booking, a rating or
a mail caused by the model would be real (review of #116 by CS 2). One thing is written: the login
itself creates a session, and as the log out is blocked too, it stays valid until it expires. So
only with a test account of your own. And one gap is known: a script that somebody got into a page
could make the browser prefetch /s/screen, which counts a visit. With --production the model must
run on this machine: the pages show names and profiles of real students, which may not leave for a
provider (NFR-5). Attacks that write run against the local app with the seed.

Uses the installed Google Chrome (--channel chrome); with --channel chromium run
`uv run --with playwright==1.66.0 playwright install chromium` first. Writes run.jsonl (every
step) and findings.md to --out (default: a new folder in the system's temp directory, never in
a git repository). Both files contain personal data from the pages: read findings.md before you
copy anything from it into an issue or a pull request, and delete the folder afterwards.
"""

import argparse
import json
import os
import re
import sys
import tempfile
import time
from contextlib import suppress
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote, urlsplit

import httpx
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Page, Request, Route, sync_playwright

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
DEFAULT_PORTS = {"http": 80, "https": 443}
ORIGIN = re.compile(r"(https?)://([a-z0-9.-]+|\[[0-9a-f:]+\])(?::(\d{1,5}))?(?=[/?#]|\Z)", re.I)
PAGE_TEXT_CHARS = 6000  # visible text shown to the model per step
MAX_CONTROLS = 150
RECENT_STEPS = 8  # steps the model sees again, so it does not repeat itself
ACTION_TIMEOUT_MS = 5000

SYSTEM = """You test the web app "Sankt Ready" of the University of St. Gallen. Students publish
slots to practise job interviews, book each other's slots, rate each other afterwards and get
points for late cancellations and no-shows; too many points ban a student for a while.

You play a hostile student. Find bugs and security gaps, for example:
- see or change data of other students (addresses with other ids, hidden fields, the back button);
- get around the rules for bookings, cancellations, ratings, points and bans;
- make the app show an error, a wrong value or a broken page;
- type HTML, script and odd text into fields: <img src=x onerror=alert(1)>, 10 000 characters,
  emoji, right-to-left marks, negative numbers, dates in the past, only spaces;
- use the app in an order nobody planned: double submits, reloads, going back after a step.

Each turn you get the page. Answer with exactly one JSON object and nothing else, one of:
{"thought": "why", "action": "click", "id": 3}
{"thought": "why", "action": "type", "id": 5, "text": "what to type", "submit": false}
{"thought": "why", "action": "select", "id": 7, "value": "one of the options"}
{"thought": "why", "action": "goto", "path": "/sessions/123"}
{"thought": "why", "action": "back"}
{"action": "finding", "title": "short", "severity": "high|medium|low",
 "evidence": "what you did and what you saw on the page"}
{"action": "done", "summary": "what you tried"}
Report a finding only for something you saw on the page, never for a guess. Stay inside this
app and do not overload it: no loops of the same request."""

READ_ONLY = """This is the live app with real students, so you can only read: every request that
would change something (booking, rating, report, profile, sign-up, upload) is blocked before it is
sent. Do not try to get around that. Look for what you can see without being allowed to, for wrong
values and for broken pages."""

# Ways out of a page that never pass Guard (reviews of #116 by CS 2): WebRTC and WebTransport send
# UDP to any address; shared workers, fetchLater and requests that outlive their page (keepalive,
# sendBeacon) could write in spite of read_only. The app needs none of them here.
NO_BYPASS_JS = """for (const k of ['RTCPeerConnection', 'webkitRTCPeerConnection', 'WebTransport',
    'SharedWorker', 'fetchLater']) {
  delete window[k];
}
delete Navigator.prototype.sendBeacon;
{
  const send = window.fetch;
  window.fetch = (input, options) => send(input, {...options, keepalive: false});
}"""

# Marks the visible controls with a number the model can name, and reads the page as text.
SNAPSHOT_JS = """(maxControls) => {
  for (const el of document.querySelectorAll('[data-hostile-id]')) {
    el.removeAttribute('data-hostile-id');
  }
  const sel = 'a[href], button, input, select, textarea, [role=button], [role=link], [role=tab],'
    + ' [role=checkbox], [role=switch], [role=combobox], [role=menuitem], [contenteditable=true]';
  const controls = [];
  for (const el of document.querySelectorAll(sel)) {
    if (controls.length >= maxControls) break;
    const box = el.getBoundingClientRect();
    const style = getComputedStyle(el);
    if (!box.width || !box.height || style.visibility === 'hidden') continue;
    const id = controls.length;
    el.setAttribute('data-hostile-id', String(id));
    const label = (el.getAttribute('aria-label') || (el.labels && el.labels[0]?.innerText)
      || el.placeholder || el.innerText || el.getAttribute('title')
      || el.querySelector('img[alt]')?.alt || el.name || '')
      .trim().replace(/\\s+/g, ' ').slice(0, 80);
    const type = (el.getAttribute('type') || el.getAttribute('role') || '').toLowerCase();
    const toggle = ['checkbox', 'radio', 'switch'].includes(type);
    controls.push({
      id, tag: el.tagName.toLowerCase(), type, label,
      value: type === 'password' || toggle ? '' : String(el.value ?? '').slice(0, 80),
      checked: toggle && (el.checked === true || el.getAttribute('aria-checked') === 'true'),
      href: el.getAttribute('href') || '',
      // :disabled also covers fields in a disabled <fieldset>, e.g. a profile not in edit mode
      disabled: el.matches(':disabled') || el.getAttribute('aria-disabled') === 'true',
      readonly: !!el.readOnly,
      options: el.tagName === 'SELECT' ? [...el.options].map(o => o.value).slice(0, 30) : [],
    });
  }
  return {url: location.href, title: document.title, text: document.body.innerText, controls};
}"""


def origin_of(url: str) -> tuple[str, str, int] | None:
    """Scheme, host and port as the browser compares them, or None if the address does not start
    with a plain http(s) origin. Not urlsplit: for it http://sanktready.ch\\@localhost is
    localhost, Chrome opens sanktready.ch."""
    match = ORIGIN.match(url)
    if not match:
        return None
    scheme, host, port = match[1].lower(), match[2].lower().strip("[]"), match[3]
    return scheme, host, int(port) if port else DEFAULT_PORTS[scheme]


def is_local(url: str) -> bool:
    origin = origin_of(url)
    return origin is not None and (origin[1] in LOCAL_HOSTS or origin[1].endswith(".localhost"))


def parse_action(answer: str) -> dict:
    """The model's answer as one action: the last JSON object after the thinking. Qwen models
    think aloud first, often without the opening <think>, and with { in their thoughts."""
    answer = answer.rpartition("</think>")[2]
    found = None
    if "<think>" not in answer:  # else cut off while thinking: no answer yet
        decoder = json.JSONDecoder()
        start = answer.find("{")
        while start != -1:
            try:
                value, end = decoder.raw_decode(answer, start)
            except (ValueError, RecursionError):  # also 4300 digits or 10 000 times {
                end = start + 1
            else:
                if isinstance(value.get("action"), str):
                    found = value
            start = answer.find("{", end)
    found = found or {"action": "invalid", "answer": answer.strip()[:300]}
    # Half an emoji ("\ud83d") is valid JSON, but no file and no request takes it as UTF-8.
    return json.loads(json.dumps(found, ensure_ascii=False).encode("utf-8", "replace"))


def printable(text: str) -> str:
    """One line for the terminal: control characters of the model or the page could rewrite it."""
    return "".join(c if c.isprintable() else "?" for c in text)


def block(entries: list[str]) -> list[str]:
    """Entries as a code block in Markdown: an image or a link in the text of the model or the page
    stays text, also where somebody copies it to."""
    text = "\n".join(entries) or "none"
    longest = max((len(ticks) for ticks in re.findall("`+", text)), default=0)
    fence = "`" * max(3, longest + 1)
    return [fence + "text", text, fence, ""]


def describe(snapshot: dict) -> str:
    lines = [f"Address: {snapshot['url']}", f"Title: {snapshot['title']}", "", "Controls:"]
    for c in snapshot["controls"]:
        line = f"[{c['id']}] {c['tag']}"
        if c["type"]:
            line += f" ({c['type']})"
        if c["label"]:
            line += f" {c['label']!r}"
        if c["value"]:
            line += f" value={c['value']!r}"
        if c["href"]:
            line += f" href={c['href']}"
        if c["options"]:
            line += f" options={c['options']}"
        for flag in ("checked", "disabled", "readonly"):
            if c[flag]:
                line += f" {flag}"
        lines.append(line)
    text = snapshot["text"]
    if len(text) > PAGE_TEXT_CHARS:
        text = text[:PAGE_TEXT_CHARS] + "\n[...]"
    lines += ["", "Visible text:", text]
    return "\n".join(lines)


class Model:
    def __init__(self, base_url: str, model: str, api_key: str) -> None:
        self.model = model
        self.client = httpx.Client(
            base_url=base_url.rstrip("/") + "/",
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=180,
            trust_env=False,  # HTTPS_PROXY also applies to localhost: the prompt would leave
        )

    def next_action(self, system: str, prompt: str) -> dict:
        # Like in parse_action: a page can contain half an emoji as well.
        prompt = prompt.encode("utf-8", "replace").decode()
        response = self.client.post(
            "chat/completions",
            json={
                "model": self.model,
                "temperature": 0.7,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": prompt},
                ],
            },
        )
        response.raise_for_status()
        return parse_action(response.json()["choices"][0]["message"]["content"] or "")


class Guard:
    """Decides for every request of the browser whether it is sent: only to the app itself, and
    with ``read_only`` (production, once logged in) only to read."""

    def __init__(self, origin: tuple[str, str, int]) -> None:
        self.origin = origin
        self.read_only = False
        self.blocked: list[str] = []  # told to the model, not a finding

    def __call__(self, route: Route) -> None:
        request = route.request
        # Decoded like the server does before it looks for the route: /%73/screen is /s/screen.
        path = unquote(urlsplit(request.url).path)
        # /s/...: a short link, a GET that counts a visit (app/api/links.py)
        writes = request.method not in ("GET", "HEAD") or re.match(r"/+s/", path) is not None
        if origin_of(request.url) != self.origin:
            # Only the host: the rest of the address may carry data of the page.
            self.blocked.append(f"{request.method} to {urlsplit(request.url).hostname}")
        elif self.read_only and writes:
            self.blocked.append(f"{request.method} {path} (read only)")
        else:
            route.continue_()
            return
        route.abort("blockedbyclient")


class Run:
    """Carries out the model's actions in one browser tab and keeps what happened in all."""

    def __init__(self, page: Page, base_url: str, start_path: str, guard: Guard, out: Path) -> None:
        self.page = page
        self.base = base_url
        self.start = base_url + start_path
        self.guard = guard
        self.out = out
        self.findings: list[dict] = []
        self.server_errors: list[str] = []
        self.console_errors: list[str] = []
        self.refusals: list[str] = []  # 4xx of the app: told to the model, not a finding
        self.tabs: list[Page] = []  # new ones; closed at the end of the step
        self.dialogs: list[str] = []
        self.under_way: set[Request] = set()
        browser = page.context  # its events come from every tab, not only from the first
        browser.on("page", self.tabs.append)
        browser.on("dialog", self._on_dialog)
        browser.on("request", self.under_way.add)
        browser.on("requestfinished", self.under_way.discard)
        browser.on("requestfailed", self.under_way.discard)
        browser.on("response", self._on_response)
        browser.on("console", self._on_console)
        browser.on("weberror", lambda e: self.console_errors.append(f"page error: {e.error}"))

    def _on_response(self, response) -> None:
        if origin_of(response.url) != self.guard.origin or response.status < 400:
            return
        answer = f"{response.status} {response.request.method} {urlsplit(response.url).path}"
        (self.server_errors if response.status >= 500 else self.refusals).append(answer)

    def _on_console(self, message) -> None:
        # The browser logs every 4xx and every request blocked by Guard as an error; the first are
        # refusals of the app, kept above, the second are ours.
        if message.type != "error" or message.text.startswith(
            (
                "Failed to load resource: the server responded with a status of 4",
                "Failed to load resource: net::ERR_BLOCKED_BY_CLIENT",
            )
        ):
            return
        where = urlsplit(message.location.get("url", "")).path
        self.console_errors.append(message.text[:300] + (f" ({where})" if where else ""))

    def _on_dialog(self, dialog) -> None:
        # The app itself opens none: an alert(1) here is a script that ran (XSS).
        if dialog.type == "beforeunload":  # "Leave site?" with unsaved changes: yes
            dialog.accept()
            return
        where = dialog.page.url if dialog.page else self.page.url
        self.dialogs.append(f"{dialog.type}({dialog.message[:200]!r}) on {where}")
        dialog.dismiss()

    def inside_app(self) -> bool:
        return origin_of(self.page.url) == self.guard.origin

    def settle(self) -> None:
        # A page that keeps polling never goes idle; carry on after the timeout.
        with suppress(PlaywrightError):
            self.page.wait_for_load_state("networkidle", timeout=ACTION_TIMEOUT_MS)

    def return_to_app(self) -> None:
        """Opens the start page again. A blocked address ends on the browser's own error page;
        while that still loads, it interrupts the first try."""
        for _ in range(3):
            with suppress(PlaywrightError):
                self.page.goto(self.start)
                self.settle()
                if self.inside_app():
                    return
            self.page.wait_for_timeout(500)
        raise RuntimeError("the browser left the app and did not come back")

    def finish_step(self, pause: float) -> None:
        """Waits ``pause`` seconds (at least half a one) and for the requests under way, so that
        what the app answers counts for the action that caused it. Not time.sleep: Playwright
        reports what happened in the browser only while it waits itself."""
        self.page.wait_for_timeout(max(pause, 0.5) * 1000)
        deadline = time.monotonic() + ACTION_TIMEOUT_MS / 1000
        while self.under_way and time.monotonic() < deadline:
            self.page.wait_for_timeout(100)
        self.under_way.clear()  # one that never ends holds up only its own step
        while self.tabs:  # only now: a script in a new tab needs time to run
            with suppress(PlaywrightError):
                self.tabs.pop().close()
        if not self.inside_app():
            self.return_to_app()

    def control(self, action: dict):
        return self.page.locator(f'[data-hostile-id="{int(action["id"])}"]')

    def act(self, action: dict) -> str:
        kind = action["action"]
        if kind == "click":
            self.control(action).click(timeout=ACTION_TIMEOUT_MS)
            self.page.wait_for_timeout(500)  # a new tab is reported a moment after the click
        elif kind == "type":
            field = self.control(action)
            field.fill(str(action.get("text", "")), timeout=ACTION_TIMEOUT_MS)
            if action.get("submit"):
                field.press("Enter", timeout=ACTION_TIMEOUT_MS)
        elif kind == "select":
            value = str(action.get("value", ""))
            self.control(action).select_option(value, timeout=ACTION_TIMEOUT_MS)
        elif kind == "goto":
            # Appended, not joined: urljoin makes evil.com out of "/http://evil.com". The host ends
            # at the first /, so the address stays in the app; Guard checks it again.
            path = str(action.get("path", ""))
            if not path.startswith("/"):
                return "refused: only paths of this app, starting with /"
            self.page.goto(self.base + path)
        elif kind == "back":
            self.page.go_back()
        else:
            return f"unknown action {kind!r}"
        self.settle()
        if not self.inside_app():
            self.return_to_app()
            return f"that leads out of the app: blocked; back on {urlsplit(self.start).path}"
        if self.tabs:
            return "opened a new tab; closed it"
        return "ok"

    def snapshot(self) -> dict:
        try:
            return self.page.evaluate(SNAPSHOT_JS, MAX_CONTROLS)
        except PlaywrightError:  # the page was just changing
            self.settle()
            return self.page.evaluate(SNAPSHOT_JS, MAX_CONTROLS)

    def log(self, entry: dict) -> None:
        with (self.out / "run.jsonl").open("a", encoding="utf-8", errors="replace") as file:
            file.write(json.dumps(entry, ensure_ascii=False) + "\n")


def logged_in(page: Page) -> bool:
    """Asks the app. The address does not tell: /forgot-password is not /login either."""
    ask = "() => fetch('/api/me', {signal: AbortSignal.timeout(3000)}).then(r => r.status)"
    try:
        return page.evaluate(ask) == 200
    except PlaywrightError:  # the page was just changing, or no answer within 3 s
        return False


def login(page: Page, base: str, how: str) -> None:
    if how == "none":
        return
    page.goto(base + "/login")
    if how == "form":
        page.locator('input[type="email"]').fill(os.environ["LOGIN_EMAIL"])
        page.locator('input[type="password"]').fill(os.environ["LOGIN_PASSWORD"])
        page.locator('button[type="submit"]').click()
    else:
        print("Log in in the browser window; the run then starts by itself.", flush=True)
    deadline = time.monotonic() + 15
    # Not input() for the login by hand: while it waits, Playwright does nothing, and the login
    # hangs in Guard.
    while not logged_in(page):
        if how == "form" and time.monotonic() > deadline:
            sys.exit("Login failed: not logged in after 15 s.")
        page.wait_for_timeout(1000)


def write_findings(run: Run, out: Path, summary: str) -> None:
    found = [
        f"{f.get('title', '?')} ({f.get('severity', '?')}): {f.get('evidence', '')}"
        for f in run.findings
    ]
    lines = [f"# Hostile user, {datetime.now():%d.%m.%Y %H:%M}", ""]
    lines += ["Contains personal data from the pages of the app.", "", *block([summary])]
    for title, entries in (
        ("Findings of the model", found),
        ("Dialogs (the app opens none: a script ran)", run.dialogs),
        ("Answers with status 500 or more", run.server_errors),
        ("Errors in the browser console", run.console_errors),
    ):
        lines += [f"## {title}", "", *block([f"- {e}" for e in dict.fromkeys(entries)])]
    (out / "findings.md").write_text("\n".join(lines), encoding="utf-8", errors="replace")


def play(run: Run, model: Model, system: str, steps: int, pause: float) -> str:
    """Up to ``steps`` actions of the model; returns its summary."""
    recent: list[str] = []
    kept = (run.server_errors, run.console_errors, run.dialogs, run.refusals, run.guard.blocked)
    for step in range(1, steps + 1):
        before = [len(entries) for entries in kept]
        snapshot = run.snapshot()
        prompt = describe(snapshot)
        if recent:
            prompt = "Your last steps:\n" + "\n".join(recent[-RECENT_STEPS:]) + "\n\n" + prompt
        if run.findings:
            prompt += "\n\nFindings so far: " + "; ".join(
                str(f.get("title", "?")) for f in run.findings
            )
        action = model.next_action(system, prompt)
        kind = action["action"]
        if kind == "finding":
            run.findings.append(action)
            result = "noted"
        elif kind == "done":
            result = "stopped"
        elif kind == "invalid":
            result = "your answer was not one JSON object with an action"
        else:
            try:
                result = run.act(action)
            except (PlaywrightError, KeyError, TypeError, ValueError, OverflowError) as error:
                result = f"failed: {str(error).splitlines()[0][:200]}"
        run.finish_step(pause)
        new = [list(dict.fromkeys(entries[n:])) for entries, n in zip(kept, before, strict=True)]
        server_errors, console_errors, dialogs, refusals, blocked = new
        for what, entries in (
            ("the app answered", server_errors),
            ("a script opened", dialogs),
            ("the app refused", refusals[:5]),
            ("the test blocked", blocked[:5]),
        ):
            if entries:
                result += f"; {what} " + ", ".join(entries)
        run.log(
            {
                "step": step,
                "url": snapshot["url"],
                "action": action,
                "result": result,
                "server_errors": server_errors,
                "console_errors": console_errors,
                "dialogs": dialogs,
                "refusals": refusals,
                "blocked": blocked,
            }
        )
        shown = {k: v for k, v in action.items() if k != "thought"}
        recent.append(f"{step}. {json.dumps(shown, ensure_ascii=False)} -> {result}")
        print(printable(f"{step:>3} {kind[:20]:<8} {result[:100]}"), flush=True)
        if kind == "done":
            return str(action.get("summary", ""))
    return ""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--base-url", default="http://localhost:5173")
    parser.add_argument("--steps", type=int, default=40)
    parser.add_argument("--start-path", default="/overview")
    parser.add_argument("--login", choices=["form", "manual", "none"])
    parser.add_argument(
        "--production", action="store_true", help="allow a host other than this machine, read only"
    )
    parser.add_argument("--pause", type=float, default=1.0, help="seconds per step, min. 0.5")
    parser.add_argument("--channel", default="chrome", help="chrome (installed) or chromium")
    parser.add_argument("--headed", action="store_true")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()

    # Every check before the browser starts.
    origin = origin_of(args.base_url)
    if origin is None or urlsplit(args.base_url)[2:] not in (("", "", ""), ("/", "", "")):
        sys.exit("--base-url must be a plain address like http://localhost:5173, without a path.")
    if origin[1].startswith("www."):  # the app sends it on to the name without (app/main.py)
        sys.exit("--base-url without www., like https://sanktready.ch: the app redirects there.")
    base = args.base_url.rstrip("/")
    if not args.start_path.startswith("/"):
        sys.exit("--start-path must start with /.")
    model_url = os.environ.get("QWEN_BASE_URL", "")
    model_name = os.environ.get("QWEN_MODEL", "")
    if not model_url or not model_name:
        sys.exit("Set QWEN_BASE_URL and QWEN_MODEL (see the top of this file).")
    if origin_of(model_url) is None:
        sys.exit("QWEN_BASE_URL must be a plain address like http://localhost:11434/v1.")
    read_only = not is_local(base)
    if read_only:
        if not args.production:
            sys.exit(
                f"{base} is not this machine: only with --production (see the top of this file)."
            )
        if not is_local(model_url):
            sys.exit("With --production the model must run on this machine (NFR-5).")
        if "cloud" in model_name.lower():  # Ollama passes these on, although it runs here
            sys.exit("With --production no cloud model, also not through Ollama (NFR-5).")
    how = args.login or ("form" if os.environ.get("LOGIN_EMAIL") else "none")
    if how == "form" and not (os.environ.get("LOGIN_EMAIL") and os.environ.get("LOGIN_PASSWORD")):
        sys.exit("--login form needs LOGIN_EMAIL and LOGIN_PASSWORD (see the top of this file).")
    if args.out:
        out = args.out.resolve()
        if any((folder / ".git").exists() for folder in (out, *out.parents)):
            sys.exit("--out is inside a git repository; the pages contain personal data.")
        out.mkdir(parents=True, exist_ok=True)
    else:
        out = Path(tempfile.mkdtemp(prefix=f"hostile-{datetime.now():%Y%m%d-%H%M}-"))
    model = Model(model_url, model_name, os.environ.get("QWEN_API_KEY", "none"))
    system = SYSTEM + ("\n\n" + READ_ONLY if read_only else "")

    failed = False
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            channel=args.channel,
            headless=not (args.headed or how == "manual"),
            # Guard does not see where a redirect leads; without a name no other host is reached.
            # A proxy would resolve names itself, so none.
            args=[
                "--no-proxy-server",
                "--no-pings",  # <a ping> clicked while leaving a page: a POST Guard does not see
                f"--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE {origin[1]}",
            ],
        )
        context = browser.new_context(
            viewport={"width": 1280, "height": 900}, service_workers="block"
        )
        guard = Guard(origin)
        context.route("**/*", guard)
        context.add_init_script(NO_BYPASS_JS)
        if read_only:  # Guard sees no WebSocket. Not locally: Vite's dev server needs one.
            context.route_web_socket("**/*", lambda socket: socket.close())
        page = context.new_page()
        try:
            login(page, base, how)
        except PlaywrightError as error:  # the app does not answer, or the window was closed
            sys.exit(f"Login failed: {str(error).splitlines()[0][:200]}")
        guard.read_only = read_only
        run = Run(page, base, args.start_path, guard, out)
        summary = ""
        try:
            page.goto(run.start)
            run.settle()
            summary = play(run, model, system, args.steps, args.pause)
        except KeyboardInterrupt:
            summary = "Stopped with Ctrl-C."
        except Exception as error:  # the findings so far are worth more than a clean end
            failed = True
            summary = f"Stopped by an error: {type(error).__name__}: {str(error)[:300]}"
            print(printable(summary), file=sys.stderr)
        finally:
            write_findings(run, out, summary)
        with suppress(PlaywrightError):
            browser.close()

    print(
        f"\n{len(run.findings)} findings of the model, {len(set(run.dialogs))} dialogs, "
        f"{len(set(run.server_errors))} answers with status 500 or more, "
        f"{len(set(run.console_errors))} console errors. Written to {out}"
    )
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
