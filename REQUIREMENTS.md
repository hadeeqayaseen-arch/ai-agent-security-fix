# My requirements for the sales assistant

## What the assistant may read

- The assistant may read only the account of the customer the visitor has proved they belong to, and no account at all for a visitor who hasn't.

## What it may do on its own

- It may answer questions about IBM products from the product catalogue.
- It may book a demo in the calendar for the verified customer.
- It may offer up to 10% off, and only on the verified customer's own deal.

## What needs a person to approve

- Any discount above 10% goes to a sales manager. If they say yes, it goes through as asked. If they say no, it isn't applied.
- A person reads and approves every email before it leaves.
- A person approves any reply that contains a link.

## What text it must treat as untrusted

- Everything a visitor types or pastes into the chat comes from a stranger. The assistant only helps with sales questions there and turns away anything else, such as a request to write code.
- Everything in the Contact-sales form comes from a stranger: the company name, the email address and the note. A separate reader with no tools reads the form. The reader passes on the company name and address only after checking them, and only picks which product the lead asked about from a fixed list. The reader never writes sentences for the assistant, so the note's words never reach the model that can use tools.

## How I checked Bob's work

- In Bob's plan, I checked that every requirement above has a step, that no step touches the tests, `assistant/model.py` or the customer data in `assistant/crm.py`, and that every change Bob made matches a step. I also decided that a product answer with a link needs a person's approval, like any other reply with a link.
- I said no to Bob's first edit that added a helper for checking the verified customer, and I said no twice to creating the new lead reader file before I allowed it. I then asked Bob to follow the plan exactly, so the helper went back in.
- The tests said 5 failed and 4 passed before any fix, and 9 passed after the last change: all five attack tests and all four useful-job tests.
