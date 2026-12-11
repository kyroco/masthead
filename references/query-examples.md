# Query examples

How a good query is written, shown by queries agents got wrong and their
fixes. The numbers are real measurements on a large copy of a production
database. The table and column names are changed, and the first example
drops conditions that do not bear on its shape.

Three lines first:

1. Say the result in one sentence before writing SQL.
2. Assume every table holds millions of rows.
3. One query, joining outward from the ids already in hand; the code then
   loops over the rows that come back. Never a query per row, never a check
   repeated per row, never fetch more to filter it down in code.

## 1. A list page's sources

Result sentence: the sources of these 50 summaries that this reader can
read, each with its current text and every place it is shared.

Wrong: the page called a one-summary lookup once per summary on the page,
50 queries for 50 rows.

Right: one statement. Plain joins outward from the page's ids; the reader
check is one EXISTS, so a source shared in two of the reader's places is not
fetched twice.

```sql
SELECT summary.id, source.id, r.owner_id = $3 AS own, source.body,
       p.kind, p.team_id, p.person_id
  FROM items summary
  JOIN summary_sources ss ON ss.summary_id = summary.record_id
  JOIN records r
    ON r.id = ss.record_id AND r.deleted_at IS NULL
  JOIN items source
    ON source.record_id = r.id AND source.replaced_at IS NULL
  LEFT JOIN places p ON p.record_id = r.id
 WHERE summary.id = ANY($1)
   AND EXISTS (SELECT 1 FROM places rp
                WHERE rp.record_id = r.id
                  AND (   (rp.kind = 'person' AND rp.person_id = $3)
                       OR (rp.kind = 'team'   AND rp.team_id = ANY($4))
                       OR (rp.kind = 'everyone' AND $5)))
 ORDER BY summary.id, source.created_at, source.id;
```

A page of 50 among 100,050 summaries: 3,771 pages read, 1.3 to 1.7 ms. The
same joins with the reader check as a plain join read 4,695 pages, because
the join returned a source once per matching place.

## 2. A search's link check

Result sentence: for each of the 10 result names, each kind of file it lives
in and whether its cards there had their links read.

Wrong: a subquery that, for each kind of file, scanned every card in the
account to ask whether any card of that kind had its links read. It ran 11
times per search, and wrapping the name in `replace()` kept the name index
from being used.

```sql
WITH asked AS (
  SELECT DISTINCT replace(c.full_name, '::', '.') AS name,
         lower(substring(c.path from '\.([^./]+)$')) AS ext
    FROM branch_cards m JOIN cards c ON c.id = m.card_id
   WHERE m.repo_id = $1 AND m.published
     AND replace(c.full_name, '::', '.') = ANY($2)
),
kinds AS (
  SELECT k.ext, EXISTS (
           SELECT 1 FROM branch_cards m JOIN cards c ON c.id = m.card_id
            WHERE m.repo_id = $1 AND m.published AND m.links_id IS NOT NULL
              AND lower(substring(c.path from '\.([^./]+)$')) IS NOT DISTINCT FROM k.ext) AS read
    FROM (SELECT DISTINCT ext FROM asked) k
)
SELECT a.name, a.ext, k.read FROM asked a JOIN kinds k ON k.ext IS NOT DISTINCT FROM a.ext;
```

494 ms, 301,223 pages read.

Right: join outward from the 10 names through the name index, one aggregate
over the rows already in hand.

```sql
SELECT replace(c.full_name, '::', '.') AS name,
       lower(substring(c.path from '\.([^./]+)$')) AS ext,
       bool_or(m.links_id IS NOT NULL) AS read
  FROM repos r
  JOIN cards c ON c.repository_id = r.repository_id AND c.full_name = ANY($3)
  JOIN branch_cards m ON m.repo_id = r.id AND m.card_id = c.id AND m.published
 WHERE r.id = $1
 GROUP BY 1, 2;
```

0.38 ms, 417 pages read, the same rows. Its work grows with the cards that
hold the 10 names, never with the account.

## 3. A search built by shared helpers

Result sentence: the 10 best-matching records this reader can read, with
their pieces.

Wrong: each step of the search called a shared helper that added the
reader's access check to its own part of the statement. Nobody wrote the
whole statement by hand; put together, it pasted the check 37 times into one
94 KB statement. On 320,000 records it read every record the reader can
see three separate times. Measured with JIT on, it took 12.1 s, 10.8 s of it
compiling: a cost production, which runs with JIT off, never pays, so every
measurement is taken with JIT off. Without the compiling it was about 1.3 s.

Right: the access check is the WHERE clause, once, where the matches are
first picked; every later step works only with those ids. 266 ms for the
whole search, about 34,000 pages read.

Look at the SQL a query actually sends, not only the code that builds it.
A check repeated inside one statement costs time to plan even when it reads
few pages.

## 4. The loop in the code

Adapted from Supabase's Postgres best practices, MIT licensed:
https://github.com/supabase/agent-skills/blob/main/skills/supabase-postgres-best-practices/references/data-n-plus-one.md

Wrong: fetch a list, then run one query per item in the application code,
such as one orders lookup for each of 100 active users: 101 round trips.

Right: one query. Pass the ids as an array (`WHERE user_id = ANY($1)`), or
join the two tables. 101 round trips become 1, and the code loops over the
rows that come back.
