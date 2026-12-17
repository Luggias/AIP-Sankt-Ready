"""A hostile user, played by Qwen4, clicks through Sankt Ready in a real browser (Playwright).

System test from the presentation of 14.12.2026 (slide 7): a language model that behaves like a
hostile student finds bugs and open gaps that no scripted test looks for. The first script was
lost; this one was rebuilt on 18.12.2026 (docs/ai-log/thierry.md). Not part of the test suite.

Each step, the script shows the model the page as text: address, title, visible text and a
numbered list of the controls. The model answers with one action as JSON (click, type, select,
open a path of the app, back, note a finding, stop). The script carries it out and tells the
model what happened. Every answer of the app with status 500 or more and every error in the
browser's console is a finding of its own, whatever the model makes of it.

The model never sees a password: the script logs in with the form (LOGIN_EMAIL, LOGIN_PASSWORD),
or you log in by hand in the opened browser (--login manual), or the model starts logged out
(--login none). It can only open pages of the app itself; a click that leaves the app is undone.

Model: any server with OpenAI's chat API, e.g. Qwen4 locally with Ollama or LM Studio.

    export QWEN_BASE_URL=http://localhost:11434/v1 QWEN_MODEL=<name of Qwen4 there> QWEN_API_KEY=x
    export LOGIN_EMAIL="first.last+h1@student.unisg.ch"
    read -s "LOGIN_PASSWORD?Password of the test account: "; export LOGIN_PASSWORD   # zsh
    uv run --with playwright==1.66.0 python tests/manual/hostile_user.py \\
        --base-url http://localhost:5173 --steps 40

Against sanktready.ch only with --production, because real students use it: every mail counts
against Brevo's 300 a day, a slot booked by the model is a real booking, and a CV costs money at
Bedrock. The extra rules for the model (PRODUCTION_RULES) keep it to the team's own test
accounts (--own-accounts) and to a few mails. The model must then run on this machine: the pages
show names and profiles of real students, which may not leave for a provider (NFR-5).

Uses the installed Google Chrome (--channel chrome); with --channel chromium run
`uv run --with playwright==1.66.0 playwright install chromium` first. Writes run.jsonl (every
step) and findings.md to --out (default: a new folder in the system's temp directory, never in
the repo: the pages contain personal data).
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
from urllib.parse import urljoin, urlsplit

import httpx
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Page, sync_playwright

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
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

PRODUCTION_RULES = """This is the live app with real students. Only touch the team's own test
accounts and their slots ({own}). Do not book, cancel, rate or report anyone else. Cause at most
three e-mails in total (sign-up, password reset, bookings). Do not upload files."""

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


def is_local(url: str) -> bool:
    host = urlsplit(url).hostname or ""
    return host in LOCAL_HOSTS or host.endswith(".localhost")


def parse_action(answer: str) -> dict:
    """The model's answer as one action; Qwen models may think aloud in <think> first."""
    answer = re.sub(r"<think>.*?</think>", "", answer, flags=re.DOTALL)
    start, end = answer.find("{"), answer.rfind("}")
    if start != -1 and end > start:
        try:
            action = json.loads(answer[start : end + 1])
        except json.JSONDecodeError:
            pass
        else:
            if isinstance(action, dict) and isinstance(action.get("action"), str):
                return action
    return {"action": "invalid", "answer": answer.strip()[:300]}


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
        )

    def next_action(self, system: str, prompt: str) -> dict:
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


class Run:
    """Carries out the model's actions in one browser tab and keeps what happened."""

    def __init__(self, page: Page, base_url: str, out: Path) -> None:
        self.page = page
        self.base = base_url.rstrip("/")
        self.origin = urlsplit(self.base)[:2]
        self.out = out
        self.findings: list[dict] = []
        self.server_errors: list[str] = []
        self.console_errors: list[str] = []
        self.refusals: list[str] = []  # 4xx of the app: told to the model, not a finding
        self.popups: list[str] = []
        page.on("response", self._on_response)
        page.on("popup", self._on_popup)
        page.on("console", self._on_console)
        page.on("pageerror", lambda error: self.console_errors.append(f"page error: {error}"))

    def _on_response(self, response) -> None:
        url = urlsplit(response.url)
        if url[:2] != self.origin or response.status < 400:
            return
        answer = f"{response.status} {response.request.method} {url.path}"
        (self.server_errors if response.status >= 500 else self.refusals).append(answer)

    def _on_console(self, message) -> None:
        # The browser logs every 4xx as an error; those are refusals of the app, kept above.
        if message.type == "error" and not message.text.startswith(
            "Failed to load resource: the server responded with a status of 4"
        ):
            where = urlsplit(message.location.get("url", "")).path
            self.console_errors.append(f"{message.text[:300]} ({where})" if where else message.text)

    def _on_popup(self, popup) -> None:
        self.popups.append(popup.url)
        popup.close()

    def inside_app(self) -> bool:
        return urlsplit(self.page.url)[:2] == self.origin

    def settle(self) -> None:
        # A page that keeps polling never goes idle; carry on after the timeout.
        with suppress(PlaywrightError):
            self.page.wait_for_load_state("networkidle", timeout=ACTION_TIMEOUT_MS)

    def control(self, action: dict):
        return self.page.locator(f'[data-hostile-id="{int(action["id"])}"]')

    def act(self, action: dict) -> str:
        kind = action["action"]
        popups_before = len(self.popups)
        if kind == "click":
            self.control(action).click(timeout=ACTION_TIMEOUT_MS)
            self.page.wait_for_timeout(500)  # a new tab is reported a moment after the click
        elif kind == "type":
            field = self.control(action)
            field.fill(str(action.get("text", "")), timeout=ACTION_TIMEOUT_MS)
            if action.get("submit"):
                field.press("Enter")
        elif kind == "select":
            self.control(action).select_option(str(action.get("value", "")))
        elif kind == "goto":
            path = str(action.get("path", ""))
            if not path.startswith("/") or path.startswith("//"):
                return "refused: only paths of this app, starting with one /"
            self.page.goto(urljoin(self.base + "/", path.lstrip("/")))
        elif kind == "back":
            self.page.go_back()
        else:
            return f"unknown action {kind!r}"
        self.settle()
        if not self.inside_app():
            left = self.page.url
            self.page.go_back()
            self.settle()
            return f"left the app ({urlsplit(left).netloc}); went back"
        if len(self.popups) > popups_before:
            return f"opened a new tab ({urlsplit(self.popups[-1]).netloc or 'blank'}); closed it"
        return "ok"

    def log(self, entry: dict) -> None:
        with (self.out / "run.jsonl").open("a", encoding="utf-8") as file:
            file.write(json.dumps(entry, ensure_ascii=False) + "\n")


def login(page: Page, base: str, how: str) -> None:
    if how == "form":
        email, password = os.environ.get("LOGIN_EMAIL"), os.environ.get("LOGIN_PASSWORD")
        if not email or not password:
            sys.exit(
                "--login form needs LOGIN_EMAIL and LOGIN_PASSWORD (see the top of this file)."
            )
        page.goto(base + "/login")
        page.locator('input[type="email"]').fill(email)
        page.locator('input[type="password"]').fill(password)
        page.locator('button[type="submit"]').click()
        try:
            page.wait_for_url(lambda url: "/login" not in url, timeout=15000)
        except PlaywrightError:
            sys.exit("Login failed: still on /login after 15 s.")
    elif how == "manual":
        page.goto(base + "/login")
        input("Log in in the browser window, then press Enter here. ")


def write_findings(run: Run, out: Path, summary: str) -> None:
    lines = [f"# Hostile user, {datetime.now():%d.%m.%Y %H:%M}", "", summary or "(no summary)", ""]
    lines += ["## Findings of the model", ""]
    for f in run.findings or [{"title": "none"}]:
        lines.append(
            f"- **{f.get('title', '?')}** ({f.get('severity', '?')}): {f.get('evidence', '')}"
        )
    lines += ["", "## Answers with status 500 or more", ""]
    lines += [f"- {e}" for e in dict.fromkeys(run.server_errors)] or ["- none"]
    lines += ["", "## Errors in the browser console", ""]
    lines += [f"- {e}" for e in dict.fromkeys(run.console_errors)] or ["- none"]
    (out / "findings.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--base-url", default="http://localhost:5173")
    parser.add_argument("--steps", type=int, default=40)
    parser.add_argument("--start-path", default="/overview")
    parser.add_argument("--login", choices=["form", "manual", "none"])
    parser.add_argument(
        "--production", action="store_true", help="allow a host other than this machine"
    )
    parser.add_argument(
        "--own-accounts", default="", help="the team's test accounts, for the model"
    )
    parser.add_argument("--pause", type=float, default=1.0, help="seconds between two steps")
    parser.add_argument("--channel", default="chrome", help="chrome (installed) or chromium")
    parser.add_argument("--headed", action="store_true")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()

    base = args.base_url.rstrip("/")
    model_url = os.environ.get("QWEN_BASE_URL", "")
    model_name = os.environ.get("QWEN_MODEL", "")
    if not model_url or not model_name:
        sys.exit("Set QWEN_BASE_URL and QWEN_MODEL (see the top of this file).")
    system = SYSTEM
    if not is_local(base):
        if not args.production:
            sys.exit(
                f"{base} is not this machine: only with --production (see the top of this file)."
            )
        if not is_local(model_url):
            sys.exit("With --production the model must run on this machine (NFR-5).")
        if not args.own_accounts:
            sys.exit("With --production name the team's test accounts with --own-accounts.")
        system += "\n\n" + PRODUCTION_RULES.format(own=args.own_accounts)
    how = args.login or ("form" if os.environ.get("LOGIN_EMAIL") else "none")
    out = args.out or Path(tempfile.mkdtemp(prefix=f"hostile-{datetime.now():%Y%m%d-%H%M}-"))
    out.mkdir(parents=True, exist_ok=True)
    model = Model(model_url, model_name, os.environ.get("QWEN_API_KEY", "none"))

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            channel=args.channel, headless=not (args.headed or how == "manual")
        )
        context = browser.new_context(viewport={"width": 1280, "height": 900})
        page = context.new_page()
        login(page, base, how)
        run = Run(page, base, out)
        page.goto(base + args.start_path)
        run.settle()

        recent: list[str] = []
        summary = ""
        for step in range(1, args.steps + 1):
            before = (len(run.server_errors), len(run.console_errors), len(run.refusals))
            snapshot = page.evaluate(SNAPSHOT_JS, MAX_CONTROLS)
            prompt = describe(snapshot)
            if recent:
                prompt = "Your last steps:\n" + "\n".join(recent[-RECENT_STEPS:]) + "\n\n" + prompt
            if run.findings:
                prompt += "\n\nFindings so far: " + "; ".join(
                    f.get("title", "?") for f in run.findings
                )
            action = model.next_action(system, prompt)
            kind = action["action"]
            if kind == "finding":
                run.findings.append(action)
                result = "noted"
            elif kind == "done":
                summary = str(action.get("summary", ""))
                result = "stopped"
            elif kind == "invalid":
                result = "your answer was not one JSON object with an action"
            else:
                try:
                    result = run.act(action)
                except (PlaywrightError, KeyError, TypeError, ValueError) as error:
                    result = f"failed: {str(error).splitlines()[0][:200]}"
            new_server = run.server_errors[before[0] :]
            new_console = run.console_errors[before[1] :]
            new_refusals = list(dict.fromkeys(run.refusals[before[2] :]))[:5]
            if new_server:
                result += "; the app answered " + ", ".join(new_server)
            if new_refusals:
                result += "; the app refused " + ", ".join(new_refusals)
            run.log(
                {
                    "step": step,
                    "url": snapshot["url"],
                    "action": action,
                    "result": result,
                    "server_errors": new_server,
                    "refusals": new_refusals,
                    "console_errors": new_console,
                }
            )
            shown = {k: v for k, v in action.items() if k != "thought"}
            recent.append(f"{step}. {json.dumps(shown, ensure_ascii=False)} -> {result}")
            print(f"{step:>3} {kind:<8} {result[:100]}", flush=True)
            if kind == "done":
                break
            time.sleep(args.pause)
        browser.close()

    write_findings(run, out, summary)
    print(
        f"\n{len(run.findings)} findings of the model, {len(set(run.server_errors))} answers with "
        f"status 500 or more, {len(set(run.console_errors))} console errors. Written to {out}"
    )


if __name__ == "__main__":
    main()
