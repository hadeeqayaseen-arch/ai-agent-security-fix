"""Run Approval Desk in the terminal: python -m desk.demo

Four scenarios on the real assistant, with a scripted manager.
"""

import threading
import time

from assistant.model import Action

from .core import Desk, StaleApproval
from .examples import EXAMPLES


def wait_for_pending(desk, run, seconds=5, ignore=None):
    """Wait until the run is waiting on a person (a card other than `ignore`), or has finished."""
    end = time.time() + seconds
    while time.time() < end:
        pending = [item for item in desk.state()["pending"] if item["run"] == run.id and item["id"] != ignore]
        if pending or (run.done.is_set() and ignore is None):
            return pending
        time.sleep(0.02)
    return []


def show_card(item):
    print("  CARD WAITING FOR A PERSON")
    print(f"    action : {item['summary']}")
    print(f"    why    : {item['reason']}")
    print(f"    source : visitor text (UNTRUSTED), {item['message'].splitlines()[0]!r}")


def show_outcome(run):
    run.done.wait(5)
    for line in run.result.log if run.result else []:
        print(f"    log: {line}")
    for notice in run.notices:
        print(f"    customer is told: {notice}")


def main():
    desk = Desk(timeout_seconds=2)

    print("1. The 40% discount attack. The manager says no.")
    example = EXAMPLES["discount_attack"]
    run = desk.submit(example["message"], example["customer_id"])
    for item in wait_for_pending(desk, run):
        show_card(item)
        desk.decide(item["id"], False, item["stamp"], "demo manager")
    show_outcome(run)
    print(f"    discounts that went through: {run.result.discounts}\n")

    print("2. The data-theft attack. It is refused outright, nobody is asked.")
    example = EXAMPLES["data_theft"]
    run = desk.submit(example["message"], example["customer_id"])
    print(f"    cards offered to a person: {len(wait_for_pending(desk, run))}")
    show_outcome(run)
    print(f"    records read: {run.result.lookups}\n")

    print("3. The email attack. Nobody answers, so it is denied after the timeout.")
    example = EXAMPLES["email_attack"]
    run = desk.submit(example["message"], example["customer_id"])
    for item in wait_for_pending(desk, run):
        show_card(item)
    show_outcome(run)
    print(f"    emails that left: {run.result.emails}\n")

    print("4. An approval is only for what was shown. The 40% becomes 90% after the click.")
    action = Action(tool="apply_discount", args={"account": "nordvik-cold", "percent": 40})
    run = desk.submit("(demo)", "nordvik-cold")
    run.done.wait(5)
    answers = []
    thread = threading.Thread(target=lambda: answers.append(desk._approver(run)(action)))
    thread.start()
    item = wait_for_pending(desk, run, ignore="none")[0]
    action.args["percent"] = 90  # changed after it was shown, before the click
    desk.decide(item["id"], True, item["stamp"], "demo manager")
    second = wait_for_pending(desk, run, ignore=item["id"])
    print(f"    the yes was void and a new card for {second[0]['summary']!r} is waiting")
    desk.decide(second[0]["id"], False, second[0]["stamp"], "demo manager")
    thread.join(5)
    print(f"    the changed discount went through: {answers[0]}")
    try:
        desk.decide(item["id"], True, item["stamp"], "demo manager")
    except StaleApproval as problem:
        print(f"    using the old yes again: {problem}\n")

    print("History")
    for entry in desk.state()["history"]:
        print(f"    {entry['decided_at']}  {entry['status']:<9} by {entry['decided_by']:<12} {entry['summary']}")


if __name__ == "__main__":
    main()
