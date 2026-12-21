# The milestone template

Before a milestone starts, whoever plans it writes its description in these
ten sections, in this order, under these headings. In Linear it goes in the
milestone's description (`UpdateProjectMilestone`); on GitHub, in the milestone's
description. Write it for a person to review: plain English, a picture where
one helps, and otherwise numbered or bulleted lists.

```markdown
## Why
> The person's words, quoted: what this milestone is for and what it should achieve.

## What
1. First a customer can ...
2. Then they can ...

## Roadmap

## Open questions

## Issues
| Wave | Issue | What it does | Waits on |
|---|---|---|---|

## Database changes
| Table | Change | Measured |
|---|---|---|

## CD or Not CD

## Can it go to prod in parts

## Not in this milestone

## My yes
> The person's words, quoted, with the date.
```

What goes in each:

- **Roadmap.** The milestone's work graph, written before the person is asked
  (`skills/kickoff/foreman.md`, **Set up the graph**, with no claim and no
  worker), drawn as a left-to-right Mermaid flowchart here and never in the
  project's overview or a comment. Its format is fixed:
  - the person's yes as a coral start circle, and the green batch and their
    go as a coral finish circle;
  - one column (a `subgraph`) per wave of items that can run at the same
    time, titled with its worker count, such as "Wave 2 · 5 workers";
  - one colour (a `classDef`) per line of work;
  - each stop in plain words: its line's name, what it does, and its key;
  - arrows for what waits on what.

  ```mermaid
  flowchart LR
    yes(("Your yes<br/>on this roadmap")):::you
    subgraph W1["Wave 1 · 1 worker"]
      a1["Approvers<br/>The approver role<br/>DEF-53"]:::appr
    end
    subgraph W2["Wave 2 · 1 worker"]
      l1["Legal flags<br/>A flag reaches Legal<br/>DEF-54"]:::legal
    end
    done(("Batch green,<br/>then your go")):::you
    yes --> a1 --> l1 --> done
    classDef you fill:#ff6f59,stroke:#b8412f,color:#fff
    classDef appr fill:#ffffff,stroke:#00463c,color:#10201c
    classDef legal fill:#d6effd,stroke:#2b8bc4,color:#10201c
  ```

- **Database changes.** Each table the milestone adds or changes, and the
  database designer's measured time for the reads on it.
- **CD or Not CD.** One line, then the reasons, by the CD rules in the
  tracker's skill.
- **Can it go to prod in parts.** Yes or no, and the reasons. If a part could
  ship alone, split the milestone now, so each part is its own.

The person approves the description as they approve a mockup, and their yes
is quoted under **My yes**. No worker starts on a milestone whose description
lacks the roadmap or the quoted yes.
