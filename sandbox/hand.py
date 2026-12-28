#!/usr/bin/env python3
"""The user's hand in T3 Code's own web page, because T3's command line cannot answer a request.

  hand.py approve TID         allow the permission the thread waits for
  hand.py decline TID         refuse it
  hand.py answer TID LABEL    pick an answer to the thread's question
  hand.py key TID WORD        fill the card in which the thread asks for a secret; use a made-up word only
  hand.py stop TID            press the stop button of the running turn

Each returns only after the box's database shows the effect. The box must be running (box.py up).
"""
import json, re, sys, time
from urllib.parse import quote

from playwright.sync_api import Error, TimeoutError as Late, sync_playwright

import box
from tasks import rows

URL, WAIT = f"http://127.0.0.1:{box.PORT}", 20


class Hand:
    def __init__(self, playwright_browser):
        """Pair a fresh browser context with the box. The pairing token is never printed."""
        link = json.loads(box.sh(f"t3 auth pairing create --ttl 5m --label hand --json --base-url {URL} 2>/dev/null", 30))
        url = next((v for v in link.values() if isinstance(v, str) and "token=" in v), None) or f"{URL}/pair#token={link.get('credential') or link.get('token')}"
        self.context = playwright_browser.new_context(viewport={"width": 1280, "height": 900})
        self.page = self.context.new_page()
        try:
            self.page.goto(url)
            self.page.wait_for_url(lambda u: "/pair" not in u, timeout=WAIT * 1000)
        except Exception as e:
            raise RuntimeError(f"pairing with the box failed ({type(e).__name__})") from None   # the message would hold the token
        self.env = (box.USERDATA / "environment-id").read_text().strip()

    def open(self, tid):
        for left in (2, 1, 0):
            try:
                return self.page.goto(f"{URL}/{self.env}/{quote(tid, safe='')}")
            except Error:   # right after pairing the app still sends itself to its start page
                if not left:
                    raise
                self.page.wait_for_timeout(1000)

    def click(self, what, tid):
        try:
            what.first.click(timeout=WAIT * 1000)
        except Late:
            raise RuntimeError(f"thread {tid}: the page shows no such button after {WAIT} s") from None

    def until(self, done, what):
        end = time.time() + WAIT
        while not done():
            if time.time() > end:
                raise RuntimeError(f"{what}: the database does not show it after {WAIT} s")
            self.page.wait_for_timeout(300)

    def pending(self, tid, question):
        return {r[0] for r in rows(f"select runtime_request_id from orchestration_v2_projection_runtime_requests where thread_id=? and status='pending' "
                                   f"and kind {'=' if question else '!='} 'user_input'", tid)}

    def respond(self, tid, question, clicks):
        before = self.pending(tid, question)
        if not before:
            raise RuntimeError(f"thread {tid} waits for no {'question' if question else 'permission'}")
        self.open(tid)
        for what in clicks:
            self.click(what, tid)
        self.until(lambda: before - self.pending(tid, question), f"thread {tid}: the {'answer' if question else 'decision'}")

    def button(self, name):
        return self.page.get_by_role("button", name=name, exact=True)

    def approve(self, tid):
        self.respond(tid, False, [self.button("Approve")])

    def decline(self, tid):
        self.respond(tid, False, [self.button("Decline")])

    def answer(self, tid, label):
        """Pick the option by its label; the page sends it by itself or with a Submit button."""
        before = self.pending(tid, True)
        if not before:
            raise RuntimeError(f"thread {tid} waits for no question")
        self.open(tid)
        self.click(self.page.get_by_role("button", name=re.compile("^" + re.escape(label))), tid)
        self.page.wait_for_timeout(1500)
        send = self.page.get_by_role("button", name=re.compile(r"^(Submit( answers?)?|Send( answers?)?)$"))
        if before - self.pending(tid, True) == set() and send.count() and send.first.is_enabled():
            send.first.click()
        self.until(lambda: before - self.pending(tid, True), f"thread {tid}: the answer")

    def key(self, tid, word):
        waits = lambda: rows("select 1 from orchestration_v2_projection_turn_items where thread_id=? and type='secret_request' and status='waiting'", tid)
        if not waits():
            raise RuntimeError(f"thread {tid} asks for no secret")
        self.open(tid)
        card = self.page.locator("form[data-v2-item-type=secret_request]").last
        try:
            card.locator("input").first.fill(word, timeout=WAIT * 1000)
        except Late:
            raise RuntimeError(f"thread {tid}: the page shows no card for a secret after {WAIT} s") from None
        self.click(card.get_by_role("button", name="Save securely", exact=True), tid)
        self.until(lambda: not waits(), f"thread {tid}: the secret")

    def stop(self, tid):
        running = lambda: rows("select 1 from orchestration_v2_projection_runs where thread_id=? and status in ('preparing','queued','starting','running','waiting')", tid)
        if not running():
            raise RuntimeError(f"thread {tid} has no running turn")
        self.open(tid)
        self.click(self.page.get_by_role("button", name=re.compile(r"^(Stop|Interrupt)", re.I)), tid)
        self.until(lambda: not running(), f"thread {tid}: the stop")


if __name__ == "__main__":
    what, *rest = sys.argv[1:] or ["help"]
    if what not in ("approve", "decline", "answer", "key", "stop") or len(rest) != (2 if what in ("answer", "key") else 1):
        sys.exit(__doc__)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        getattr(Hand(browser), what)(*rest)
        browser.close()
    print("done")
