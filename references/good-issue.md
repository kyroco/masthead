# What a good issue looks like

Every issue is written for a person to review, not a model: plain English, a
picture where one helps, and otherwise numbered or bulleted lists that say
simply, in plain words, what it is and what we mean.

| # | Principle | Where it goes in the issue |
|---|---|---|
| 1 | It clearly states the goal of this issue from a customer perspective (the why) | Why |
| 2 | It clearly states the interactions with the customer, what they see and what we say to them (the what) | What happens, and the Words shown column |
| 3 | It clearly defines the UI where appropriate through a pointer to a mockup that has been reviewed | Mockup |
| 4 | It clearly states the expected outcomes (Given, When, Then) | Scenarios, only what this issue changes |
| 5 | It clearly defines what ifs (edge cases) | Scenarios, one row for each this issue adds or changes |
| 6 | It defines expected system behavior for empty states, invalid inputs, timeouts, and unauthorized access | Scenarios, one row for each this issue adds or changes; one the product already handles goes in What must still be true |
| 7 | It clearly spells out non-functional requirements | Non-functional requirements |
| 8 | It clearly lists explicit non-goals and existing behaviors that must remain untouched | What must still be true, with the test found for each behavior this change could break, and Non-goals, and what must not change |
| 9 | It identifies the relevant repository, existing components, API endpoints, or database tables affected (or explicitly states if they are net-new) | What it touches, with the database designer's SQL and the tests this issue changes |
| 10 | It specifies any telemetry or logging required to verify it in production | Telemetry |
| 11 | It separates confirmed facts from assumptions, and explicitly flags any ambiguities that require human sign-off before execution | Facts and assumptions, and Open questions |

For principles 4, 5 and 6, each scenario becomes a test, so a scenario for
something the product already does becomes a test we already have. That
behavior goes in What must still be true when this change could break it, with
the test found for it. Finding none means only that nobody found one. The
worker and the reviewer settle it with the code in front of them.

For principle 11, a fact is only as strong as its source. What the code does
is a fact about what is built, never a ruling on what the person wants: a step
or fact taken from the code says "From the code, not a ruling", and its source
in Facts and assumptions reads "the code, file:line", never "settled". The
issue review puts each one to the person first.

## Examples

A made-up app where people share files with a team.

| Principle | Weak | Good |
|---|---|---|
| 2, the what | "Ask before sharing." | "Share these 3 files with Design? Everyone in Design can open them." |
| 5, what ifs | Yes shares the files; nothing else is said | Yes: shared, "3 files shared with Design." No: nothing shared, "Nothing was shared." Cancel: nothing shared, nothing said. Question expired: "Your question timed out. Please try again." |
| 5 and 6, what the product already does | A scenario: "A person who is not on the team opens the link. They are refused, as today." | No scenario. In What must still be true: "A person who is not on the team is refused: `share_test.py`, 'someone outside the team cannot open a shared file'." |
| 6, unauthorized | "Refused." | "Only the file's owner can share it. Please ask Dana Lee, who owns it." |
| 7, non-functional | "Should be fast." | "The share list loads as fast as the database designer's measured query, and its time does not grow with the size of the team." |
| 8, non-goals | Nothing said | "Sharing a whole folder is not in this issue. Sharing from the mobile app must not change." |
| 11, facts and assumptions | "Teams are small." | "Confirmed: the largest team has 2,140 people (count run Jan 4). Assumed: nobody shares more than 50 files at once. Needs sign-off. From the code, not a ruling: a shared file can be shared again (the code, share.py:88)." |
