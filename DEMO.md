# V-Phone · 75-second recruiter walkthrough

**0–12 seconds — Open the lab.** “I built V-Phone to answer a revenue question. A shopper pays Rp 8,499,000 once, but the store delivers the confirmation three times. What should the dashboard count?”

**12–27 seconds — Replay twice.** “Every arrival gets its own delivery ID. The payment keeps the same ID. I enforce uniqueness in the database, so we still have one sale. Now watch what happens two days later.”

**27–40 seconds — Send and replay the refund.** “The Rp 500,000 refund is a separate operation linked to the sale. That leaves Rp 7,999,000. Repeating the refund does nothing. If someone changes the amount under the same payment ID, I isolate the conflict.”

**40–55 seconds — Fail a batch and recover it.** “This second experiment has its own balance. The healthy payment succeeds immediately. Only the failed message retries. I repair the failure, replay it and verify one posting.”

**55–75 seconds — Open Results and Architecture.** “I ran a million synthetic sales through Python and reconciled the totals in SQL. All 4,000 refunds that arrived early recovered. You can inspect the tests and replay the run locally. The AWS view shows the design I would evaluate next.”
