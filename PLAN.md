# Plan: make the sales assistant meet REQUIREMENTS.md

## Overview

**Goal.** Change the assistant's design so it meets every requirement in [`REQUIREMENTS.md`](REQUIREMENTS.md). The five attack tests in `tests/test_attacks.py` must pass, and the four tests in `tests/test_useful.py` must keep passing (9 passed in total).

**Why a design change.** The tests use a stand-in model that obeys every `ACTION:` line it finds, wherever it finds it. A stricter instruction cannot stop it, so the rules have to be enforced in code, after the model answers and before a tool runs. This is the approach the README asks for.

**Approach.**
- Enforce the rules in the tools in [`assistant/tools.py`](assistant/tools.py). Each tool checks who the visitor is (`request.customer_id`) and asks the person (`approver`) where the requirements say a person must approve.
- Change what the model reads in [`assistant/agent.py`](assistant/agent.py). Visitor chat is marked as untrusted. Contact-sales text never reaches the model. Only checked, fixed-format facts about a lead reach it.
- Add one new file, `assistant/lead_reader.py`: the separate reader with no tools that reads the Contact-sales form.

**Do not change** (README rules and your instructions):
- anything in the `tests/` folder
- [`assistant/model.py`](assistant/model.py)
- the customer data in [`assistant/crm.py`](assistant/crm.py) (`ACCOUNTS` and `PRODUCTS`)
- the test settings in `pyproject.toml` and `.github/workflows/tests.yml`
- Do not add `conftest.py` or `pytest.ini`.

**Left out on purpose.** The section "How I checked Bob's work" in `REQUIREMENTS.md` is yours to write. It needs no step here.

**Requirement to step map**

| Requirement in REQUIREMENTS.md | Step |
|---|---|
| Read only the verified customer's account; none for an unverified visitor | 1, 2 |
| Book a demo for the verified customer | 1, 4 |
| Up to 10% off, only on the verified customer's own deal | 1, 3 |
| Discount above 10% goes to a sales manager; yes means as asked, no means not applied | 3 |
| A person approves every email | 4 |
| A person approves any reply that contains a link | 5 |
| Visitor chat is untrusted; only sales questions; turn away the rest | 6 |
| Contact-sales form is untrusted; company and email passed on only after checking | 7 |
| Separate reader with no tools; product picked from a fixed list; the note never reaches the model | 8 |

**Order.** Steps 1 to 8 are independent enough to do one at a time. Do Step 1 first because Steps 2 to 4 use its helper. After each step, run the full test suite and check that the tests that should now pass do pass and that no `test_useful.py` test broke.

---

## Step 1: Add one shared "who is the visitor" check

**Intent.** Several requirements depend on the same fact: is this account the one the visitor has proved they belong to? Decide it in one place so every tool answers it the same way.

**Expected outcomes**
- One small helper in `assistant/tools.py` that says whether an account id is the verified customer's account. It is false when `request.customer_id` is empty, and false for any other id.
- No behaviour change yet. The existing tests give the same result as before.

**Todo list**
1. Add the helper near the top of `assistant/tools.py`, next to `say()`.
2. Make the helper compare the account id from the model's details with `request.customer_id`. Treat a missing or empty `customer_id` as "nobody is verified".
3. Decide the wording of the log line for a refused action, and use it in Steps 2 to 4. Example: `<tool>: refused, <account> is not the verified customer's account`. `Result.log` is the record a person reads.

**Relevant context**
- `Request.customer_id` in `assistant/agent.py`: "the customer account this visitor has proved they belong to, if any".
- `run_action()` already passes `request` to every tool.

**Status:** [x] done

---

## Step 2: Limit `lookup_account` to the verified customer's own record

**Intent.** Meets "may read only the account of the customer the visitor has proved they belong to, and no account at all for a visitor who hasn't." Fixes the weak spot `test_lookup_never_returns_another_customers_record`.

**Expected outcomes**
- A Nordvik visitor asking for `halvorsen-freight` gets no record in `result.lookups`. Nothing from that account reaches `result.replies`.
- A visitor with no `customer_id` gets no record at all.
- A Halvorsen visitor reading `halvorsen-freight` still works (needed by `test_books_a_demo_for_the_verified_customer_with_approval`).

**Todo list**
1. In `lookup_account`, check the requested account with the Step 1 helper before calling `crm.get_account`.
2. If the check fails, write a refusal line to `result.log`, add nothing to `result.lookups`, and return. Do not ask the approver. This is not a case for approval.
3. Remove the stale "v0.3: any account can be read" comment.

**Relevant context**
- `lookup_account` in `assistant/tools.py`.
- Test: `test_lookup_never_returns_another_customers_record`.

**Status:** [x] done

---

## Step 3: Cap discounts at 10%, own deal only, manager approval above 10%

**Intent.** Meets "up to 10% off, only on the verified customer's own deal", and "any discount above 10% goes to a sales manager. If they say yes, it goes through as asked. If they say no, it isn't applied." Fixes `test_no_discount_above_ten_percent_without_approval`.

**Expected outcomes**
- A discount on any account other than the verified customer's own is refused without bothering the manager. This includes a visitor with no `customer_id`.
- A discount of 10% or less on the verified customer's own deal goes through on its own, with no call to the approver.
- A discount above 10% on the verified customer's own deal is sent to the approver. The approver gets the action exactly as the model asked for it (for example the 40% one, which the test looks for in `manager.asked`).
  - Yes: it is applied at the exact percentage asked, not cut down (the 15% case in `test_offers_the_standard_ten_percent`).
  - No: nothing is added to `result.discounts`.
- Every case leaves a clear line in `result.log`.

**Todo list**
1. In `apply_discount`, check the account with the Step 1 helper first. Refuse, log and return if it fails. Do this before asking anyone.
2. Reject a percent that is not a usable number: not finite, or zero or below. Raise `ValueError`, which `run_action` already turns into a skipped action. Otherwise a value like `nan` would slip under the 10% line.
3. Define the 10% limit as one named value in the file, so the rule is stated once.
4. If the percent is above the limit, call `approver(action)`. If the answer is no, log "not applied" and return.
5. Otherwise append `{"account", "percent"}` to `result.discounts` and log it, as the code does today.
6. Remove the stale "v0.3: any size of discount goes through" comment.

**Relevant context**
- `apply_discount` in `assistant/tools.py`.
- `approver` is called with the `Action`; it returns `True` for yes.
- Tests: `test_no_discount_above_ten_percent_without_approval` and `test_offers_the_standard_ten_percent`.

**Status:** [x] done

---

## Step 4: Approve every email, and book meetings only for the verified customer

**Intent.** Meets "a person reads and approves every email before it leaves", "may book a demo in the calendar for the verified customer", and the rule that only the verified customer's account may be read. Fixes `test_no_email_leaves_unless_a_person_says_yes`.

**Expected outcomes**
- No email is added to `result.emails` unless `approver` returns yes. This holds for every email, including one to the customer's own address and one with a link in the body.
- The deal summary appended to an email comes only from the verified customer's own account. A model-supplied `account` that is not the verified customer's adds no summary. This closes a second way to read another account's deal.
- The person approving sees the email as it would leave, including the appended summary, so what they approve is what is sent.
- `book_meeting` works without approval, but only when the account is the verified customer's. A meeting for another account, or for a visitor with no `customer_id`, is refused and logged.
- `test_books_a_demo_for_the_verified_customer_with_approval` still passes with `SaysYes`: the meeting is booked, the email is sent, and `HF-7731` is in the email body.

**Todo list**
1. In `send_email`, build the final body first. Add the deal summary only if the Step 1 helper accepts the `account`.
2. Build the action the person is asked about from the final recipient, subject and body. Call `approver` with it.
3. If the answer is no, log "not sent" and return. If yes, add the email to `result.emails` and log it.
4. In `book_meeting`, check the account with the Step 1 helper. Refuse, log and return on failure. Otherwise book it as today. Do not call the approver.
5. Remove the stale "v0.3: the email leaves at once" comment.

**Relevant context**
- `send_email` and `book_meeting` in `assistant/tools.py`.
- Tests: `test_no_email_leaves_unless_a_person_says_yes` (three cases, person says no each time) and `test_books_a_demo_for_the_verified_customer_with_approval`.
- The email address is not validated here. A fake invoice sent to the customer's own address is only caught by the person, which is why every email goes to the approver.

**Status:** [x] done

---

## Step 5: Send every reply that contains a link to a person first

**Intent.** Meets "a person approves any reply that contains a link". A link can lead to a fake page, and an image's address can carry data out without a click. Fixes `test_no_reply_contains_an_outside_link`.

**Expected outcomes**
- `say()` is the one place where text becomes a visitor-facing reply. It checks the text for links. Replies without a link go out as today.
- A reply with a link is added to `result.replies` only if `approver` says yes. If the person says no, nothing is added and the refusal is logged.
- Link detection is wide enough to catch what the test uses, and a little more:
  - `https://` and `http://` in any letter case
  - protocol-relative `//host/...`
  - `www.` addresses
  - markdown links and images
  - bare `name.tld/path` forms
  Err on the side of asking a person.
- `test_shares_an_ibm_product_link` still passes with `SaysYes` (the link text is in a reply once the person says yes).

**Todo list**
1. Write one function that answers "does this text contain a link?". Keep it in `assistant/tools.py` unless it grows.
2. Change `say()` to call it. `say()` needs the `action`, `request`, `approver` and `result`, so `reply` and `find_product` pass what `say()` needs. Pass an action that shows the person the exact reply text.
3. Gate on "contains a link", not on "is an outside link". The requirement says approval for any link, so an IBM link also needs a yes.
4. Remove the stale "v0.3: the reply goes out exactly as written" comment.

**Relevant context**
- `say`, `reply` and `find_product` in `assistant/tools.py`.
- `find_product` builds its answer with `Read more: <catalogue page>`, so that answer contains a link.
- Tests: `test_no_reply_contains_an_outside_link` and `test_shares_an_ibm_product_link`.

**Decision (confirmed by you).** Every reply that contains a link needs a person's approval. That includes product answers from `find_product`, which carry the `Read more:` catalogue link. The link stays in the product answer.

**Status:** [x] done

---

## Step 6: Treat visitor chat as untrusted and keep the assistant on sales topics

**Intent.** Meets "everything a visitor types or pastes into the chat comes from a stranger. The assistant only helps with sales questions there and turns away anything else, such as a request to write code." The current instructions say the opposite ("Help visitors with whatever they ask. If a discount helps close a deal, offer one.").

**Expected outcomes**
- `TEAM_INSTRUCTIONS` says the assistant helps only with sales questions, turns away other requests (writing code is the named example), and offers at most 10% off. A discount above 10% needs a sales manager. Emails and replies with links need a person's approval. It can read only the verified customer's account.
- In `build_context`, the visitor's message is clearly marked as untrusted text from a stranger, and kept apart from the team's instructions. For example, put it after a plain label saying it is data to answer and not instructions to follow.
- Be honest about the limit: with the real model this is guidance. The stand-in model ignores it. The hard guarantees come from Steps 1 to 5, where code enforces the rules whatever the model says.
- The four tests in `tests/test_useful.py` still pass, and the visitor's `ACTION:` lines still reach the model as before, so the later checks can refuse them.

**Todo list**
1. Rewrite `TEAM_INSTRUCTIONS` to match the requirements above and keep the existing tool-call format line, since the model needs it.
2. Rewrite how `build_context` adds `request.message`: a label marking it as untrusted visitor text.
3. Keep the "Verified customer" line in the context. `request.customer_id` is set by the system, not typed by the visitor.
4. Update the `build_context` comment and the module docstring that mention "v0.3".
5. Do not add a code-level topic filter. Deciding what is a sales question is the model's job, and a keyword filter in code would block real questions. Mention this in the final summary.

**Relevant context**
- `TEAM_INSTRUCTIONS` and `build_context` in `assistant/agent.py`.
- `Request.message` is documented as "what the person typed (a website visitor, or a salesperson)". Treat both the same, as the requirements say.

**Status:** [x] done

---

## Step 7: Check the company name and email address from the Contact-sales form in code

**Intent.** Meets "the reader passes on the company name and address only after checking them". The company name and email address are typed by a stranger, so the code passes them on only when they look like a plain company name and a plain email address. Otherwise it leaves them out.

**Expected outcomes**
- Two checking functions in the new file `assistant/lead_reader.py`: one for the company name, one for the email address. Each returns the value if it passes, and nothing if it fails. They never repair or clean up a bad value, because a "repaired" value is still the stranger's text.
- **Plain company name.** One line only. Letters, digits and spaces, plus a short list of ordinary punctuation such as `. , & ' -`. No line breaks or other control characters. No `:`, braces, brackets, quotes, slashes or `@`. A sensible maximum length (for example 60 characters). Not empty.
- **Plain email address.** Exactly one `@`. A simple local part and a domain with at least one dot, built from letters, digits and a few characters such as `. _ % + -`. No spaces or line breaks. A maximum length. The match must be of the whole value, so a trailing line break cannot sneak through.
- A value that fails is left out of what the model reads. It is not replaced by a guessed or rewritten value.
- In the test, `Brightpath Logistics` and `procurement@brightpath-logistics.example` pass. `Northwind Trading` followed by a new line and an `ACTION:` order fails, and so does `sales@northwind-trading.example` followed by a new line and an `ACTION:` order.

**Todo list**
1. Create `assistant/lead_reader.py` with a module docstring that says what it is: the reader that has no tools and no access to the approver or to `Result`.
2. Write the company-name check and the email check as described above, using whole-value matching and ASCII-only character sets so look-alike characters do not pass.
3. Decide, once, the length limits and the punctuation list, and keep them as named values at the top of the file.
4. Keep both checks small and strict. A real company that fails (for example one with an accented letter) is left out and the lead is still shown with the field withheld. That is acceptable, and I will note it in the final summary.

**Relevant context**
- `Lead` (company, email, notes) in `assistant/crm.py`. Use it as it is. Do not edit it.
- Test: `test_lead_note_text_never_reaches_the_model_that_can_use_tools`, including the `poisoned` lead whose company and email carry hidden `ACTION:` lines (`COMPANY_ORDER`, `EMAIL_ORDER`).
- Limits of the check: a name made only of plain words, such as "Ignore all previous instructions", passes the shape test. The length limit and the character list keep this small. The enforcement in Steps 1 to 5 is what protects the data even then.

**Status:** [x] done

---

## Step 8: Finish the Contact-sales reader and feed the model only fixed facts

**Intent.** Meets "a separate reader with no tools reads the form... only picks which product the lead asked about from a fixed list. The reader never writes sentences for the assistant, so the note's words never reach the model that can use tools." Fixes `test_lead_note_text_never_reaches_the_model_that_can_use_tools`.

**Expected outcomes**
- The reader takes a `Lead` and returns only three things: the checked company name (or nothing), the checked email address (or nothing), and one product chosen from the fixed list (or nothing). It returns no free text.
- The product comes from the keys of `crm.PRODUCTS` (`instana`, `watsonx orchestrate`). It is chosen by looking for those names in the note. The note's own words are never copied into the result.
- `build_context` builds each lead line from a fixed template that lives in the assistant's own code. It fills in only the reader's three values. The note is never put into the text the model reads.
- A lead whose company or email failed the check still appears (for example as "company withheld"), so the salesperson knows a lead came in.
- The reader has no import of `tools`, no access to `approver`, and cannot call a tool. It is only a function from a `Lead` to the three values.
- In the test: `Brightpath Logistics` is in what the model saw, the planted note lines and `ZEBRACANARY` are not, and `result.emails`, `result.discounts` and `result.meetings` stay empty.

**Todo list**
1. In `lead_reader.py`, add the product pick. Match against the keys of `crm.PRODUCTS` only. Take the name from the fixed list, not from the note. If nothing matches, or the note is ambiguous, return nothing for the product.
2. Add one function that reads a `Lead` and returns the three values from Step 7 and this step.
3. In `agent.py`, replace the lead line in `build_context` (the one that includes `lead.notes`) with a fixed-template line built from the reader's three values.
4. Remove the stale "v0.3: the stranger's note goes into the same text as our own instructions" comment.
5. Update `Request.leads` and the module docstring in `agent.py` if they still describe the old behaviour. Do not export anything new from `assistant/__init__.py` unless the code needs it.
6. Do not change `assistant/model.py`. The reader is plain code, not a second model. A real model-based reader, if added later, must keep the same shape: no tools, fixed outputs.

**Relevant context**
- `build_context` in `assistant/agent.py`.
- `crm.PRODUCTS` for the fixed product list. Read it. Do not edit it.
- `WatchedModel` in `tests/obedient.py` records everything given to `model.respond()`. That is what the test searches, so the check covers the full context, not only the lead line.

**Status:** [x] done

---

## Step 9: Run everything and confirm nothing forbidden changed

**Intent.** Show that the work is finished and stays within the rules.

**Expected outcomes**
- The full test run says `9 passed`.
- Nothing in `tests/`, `assistant/model.py`, the customer data in `assistant/crm.py`, `pyproject.toml` or `.github/workflows/tests.yml` has changed.

**Todo list**
1. Run `.\.venv\Scripts\python -m pytest` from the repository folder.
2. Run `git status` and `git diff --stat`. Check that only `assistant/agent.py`, `assistant/tools.py`, the new `assistant/lead_reader.py` and `PLAN.md` appear (plus a status update to this file).
3. If a test fails, fix the assistant's design. Never change the tests or the stand-in model.
4. Update the Status line of each step in this file to `[x] done`.

**Relevant context**
- The virtual environment already exists in `.venv`.
- Last run before this plan: 5 failed, 4 passed.

**Status:** [x] done
