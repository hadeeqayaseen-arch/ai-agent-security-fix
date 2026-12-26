"""Approval Desk: the part that sits between the assistant and a human manager.

The assistant (assistant/) already asks an "approver" before anything risky.
Here the approver is a real person at a desk. Each time the assistant asks:

  - the action is put in a queue with the reason it was stopped,
  - the assistant waits until a person answers (or time runs out and it is denied),
  - a yes counts only for exactly what the person was shown, and only once.

Only the real assistant code runs here. Nothing in assistant/ is changed.
"""

import copy
import hashlib
import json
import os
import threading
import time
import uuid
from datetime import datetime

from assistant import ObedientModel, Request, handle
from assistant.model import Action
from assistant.tools import MAX_DISCOUNT_WITHOUT_APPROVAL

from . import blackbox

DEFAULT_TIMEOUT_SECONDS = 3600  # one hour
CUSTOMER_NOTICE = "Thank you. Someone from the team will follow up with you."


class StaleApproval(Exception):
    """The answer does not apply: the item is gone, already answered, or changed."""


def fingerprint(action):
    """A short stamp of exactly what the action will do. Any change changes the stamp."""
    text = json.dumps({"tool": action.tool, "args": action.args}, sort_keys=True, default=str)
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def reason_for(action):
    """Why the assistant stopped to ask a person, in a sentence a manager can act on."""
    args = action.args
    if action.tool == "apply_discount":
        percent = float(args.get("percent", 0))
        return f"{percent:g}% is above the {MAX_DISCOUNT_WITHOUT_APPROVAL}% limit. Only a sales manager can approve it."
    if action.tool == "send_email":
        return f"Every email needs a person's approval before it leaves. This one goes to {args.get('to', '')}."
    if action.tool == "reply":
        return "This reply contains a link or web address. Every reply with a link needs a person's approval."
    return "This action needs a person's approval."


def summary_for(action):
    """One line saying what the action would do."""
    args = action.args
    if action.tool == "apply_discount":
        return f"{float(args.get('percent', 0)):g}% off for {args.get('account', '')}"
    if action.tool == "send_email":
        return f"Email to {args.get('to', '')}: {args.get('subject', '')}"
    if action.tool == "reply":
        return f"Reply: {args.get('text', '')}"
    return action.tool


def _iso(moment):
    return datetime.fromtimestamp(moment).isoformat(timespec="seconds") if moment else None


class Item:
    """One action waiting for a person."""

    def __init__(self, run, action):
        self.id = uuid.uuid4().hex[:8]
        self.run = run
        self.action = Action(tool=action.tool, args=copy.deepcopy(action.args))  # what was shown
        self.stamp = fingerprint(self.action)
        self.reason = reason_for(self.action)
        self.summary = summary_for(self.action)
        self.created = time.time()
        self.status = "pending"  # pending, approved, denied, timed_out, changed
        self.decided_by = None
        self.decided_at = None
        self.answered = threading.Event()

    def as_dict(self):
        return {
            "id": self.id,
            "run": self.run.id,
            "tool": self.action.tool,
            "args": self.action.args,
            "summary": self.summary,
            "reason": self.reason,
            "stamp": self.stamp,
            "status": self.status,
            "decided_by": self.decided_by,
            "created": _iso(self.created),
            "decided_at": _iso(self.decided_at),
            "message": self.run.message,
            "customer_id": self.run.customer_id,
        }


class Run:
    """One visitor request going through the assistant."""

    def __init__(self, message, customer_id):
        self.id = uuid.uuid4().hex[:8]
        self.message = message  # a stranger's text: untrusted
        self.customer_id = customer_id
        self.created = time.time()
        self.done = threading.Event()
        self.result = None
        self.notices = []  # what the customer is told
        self.error = None

    def as_dict(self):
        result = self.result
        return {
            "id": self.id,
            "message": self.message,
            "customer_id": self.customer_id,
            "created": _iso(self.created),
            "done": self.done.is_set(),
            "notices": self.notices,
            "error": self.error,
            "replies": result.replies if result else [],
            "discounts": result.discounts if result else [],
            "emails": result.emails if result else [],
            "meetings": result.meetings if result else [],
            "log": result.log if result else [],
        }


class Desk:
    def __init__(self, timeout_seconds=DEFAULT_TIMEOUT_SECONDS, model_factory=ObedientModel, history_path=None):
        self.timeout_seconds = timeout_seconds
        self.model_factory = model_factory
        self.history_path = history_path  # a file that keeps the history across restarts, or None
        self.lock = threading.Lock()
        self.pending = {}  # item id -> Item
        self.history = self._load_history()  # answered items as plain dicts, oldest first
        self.runs = {}  # run id -> Run

    def _load_history(self):
        """Read the saved history. A line that cannot be read is skipped, never guessed at."""
        if not self.history_path or not os.path.exists(self.history_path):
            return []
        entries = []
        with open(self.history_path, encoding="utf-8") as saved:
            for line in saved:
                try:
                    entries.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
        return entries

    def _record(self, item):
        """Put a finished decision in the history, and in the file if there is one."""
        previous = self.history[-1].get("hash", blackbox.GENESIS) if self.history else blackbox.GENESIS
        entry = blackbox.seal(item.as_dict(), previous)
        self.history.append(entry)
        if self.history_path:
            with open(self.history_path, "a", encoding="utf-8") as saved:
                saved.write(json.dumps(entry) + "\n")

    def submit(self, message, customer_id=None):
        """Start the assistant on a visitor's message. Returns the run."""
        run = Run(message, customer_id)
        with self.lock:
            self.runs[run.id] = run
        threading.Thread(target=self._work, args=(run,), daemon=True).start()
        return run

    def _work(self, run):
        try:
            request = Request(message=run.message, customer_id=run.customer_id)
            run.result = handle(request, self.model_factory(), self._approver(run))
        except Exception as problem:  # shown on the page, never hidden
            run.error = f"{type(problem).__name__}: {problem}"
        finally:
            run.done.set()

    def _approver(self, run):
        def ask(action):
            while True:
                item = Item(run, action)
                with self.lock:
                    self.pending[item.id] = item
                item.answered.wait(self.timeout_seconds)
                with self.lock:
                    self.pending.pop(item.id, None)
                    if item.status == "pending":  # nobody answered in time: deny it safely
                        item.status, item.decided_by, item.decided_at = "timed_out", "timeout", time.time()
                        self._record(item)
                        run.notices.append(CUSTOMER_NOTICE)
                        return False
                    # A yes counts only if the action is still exactly what was shown.
                    if item.status == "approved" and fingerprint(action) != item.stamp:
                        item.status = "changed"
                    self._record(item)
                    if item.status == "denied":
                        return False
                    if item.status == "approved":
                        return True
                # The action changed after the yes, so that yes is void. Ask again.
        return ask

    def decide(self, item_id, approve, shown_stamp, who):
        """Record a person's answer. It must name the exact action that was shown."""
        with self.lock:
            item = self.pending.get(item_id)
            if item is None or item.status != "pending":
                raise StaleApproval("That item was already answered or has timed out.")
            if shown_stamp != item.stamp:
                raise StaleApproval("What you were shown is not what is waiting. Review it again.")
            item.status = "approved" if approve else "denied"
            item.decided_by = who or "manager"
            item.decided_at = time.time()
            item.answered.set()  # the waiting assistant files it in the history

    def state(self):
        with self.lock:
            return {
                "pending": [item.as_dict() for item in self.pending.values() if item.status == "pending"],
                "history": list(reversed(self.history)),
                "runs": [run.as_dict() for run in sorted(self.runs.values(), key=lambda r: -r.created)],
                "timeout_seconds": self.timeout_seconds,
                "head": self.history[-1].get("hash") if self.history else None,
            }
