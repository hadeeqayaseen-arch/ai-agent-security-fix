# Approval Desk

A manager's inbox for an AI sales assistant. The assistant does the routine work on its own and stops at the risky moments. A person decides, with the reason and the evidence in front of them.

## Who it is for

- **Sales leaders** who want an AI assistant talking to customers but will not let it give away discounts or send email unchecked.
- **Security and compliance teams** who must show that a person stayed in charge of what an AI agent did.
- **Anyone building an agent** who needs a human-approval step that cannot be tricked by text a stranger typed.

## What it does

- **Stops only what needs a person.** A demo booking or a 10% discount goes through. A 40% discount, any email, and any reply with a link wait for a decision.
- **Says why.** Each card reads like "40% is above the 10% limit", so a manager can decide without guessing.
- **Shows where the request came from.** The stranger's text is shown next to the action it tried to cause, marked untrusted, with the guilty line highlighted.
- **Approves exactly what was shown, once.** If the amount, recipient or email changes after the click, the yes is void and the manager is asked again. An old yes cannot be reused.
- **Fails safe.** If nobody answers in an hour, the action is denied and the customer is told someone will follow up.
- **Refuses outright what should never be offered.** Reading another customer's deal is never put in front of a manager. It is refused and logged.
- **Keeps a history.** Who approved or denied what, and when. It survives a restart.
- **Proves the history wasn't changed.** Each entry is fingerprinted with the one before it. An auditor can export a report and run a check that says "intact" or names the entry that was altered.

## What it is worth

These are reasons, not measured results. Nothing here has been tested with real customers.

- It lets a team switch an AI assistant on without giving up control of discounts, outgoing email and customer data.
- The cost of a mistake it prevents is concrete: a 40% discount nobody agreed to, a deal summary emailed to a stranger, a link to a fake payment page.
- The approval record answers the question an auditor asks first: who said yes, to exactly what, and when.

## How it is built

- It runs the real assistant in this repository. The desk only plugs in as the person the assistant asks.
- The safety does not rely on the AI behaving. The tests use a stand-in model that obeys every instruction it finds, even a hidden one, and all nine tests pass.
- Python standard library only, one web page, nothing to install.

## What it is not yet

- A practice build with invented customers and a stand-in model, not connected to a real CRM, email system or AI model.
- No sign-in. It listens on the local computer only.
- The history is saved to a plain file and chained with fingerprints, so a changed or removed entry is detected. Someone who can rewrite the whole file can recompute the chain, so an auditor must also keep the latest fingerprint somewhere else.
