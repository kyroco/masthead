# Writing tests: principles and examples

## 1. The principles

0. Before you write a test, find what already covers the behavior: another
   test, a migration, a check the build already runs, or a one-time job that
   has finished. Section 5 says how. Then change that test, or write nothing.
1. A test checks what someone can see: a result, the rows, who can do what,
   the error they get. Never how the code gets there.
2. Rewrite the code without changing what it does, and every test stays green.
3. A test fails only when something a customer would notice is broken.
4. Start from the state production starts in, and act the way a user or
   caller does. Never stub the database or the code the test is about: a
   stub returns what you expect, so the test passes while that code crashes.
5. Same answer every run: no clocks, sleeps or row order.
6. Its name and its failure say what broke, without reading the code.
7. Speed, load and query shape aren't tests. The database designer measures
   them.
8. A test never checks wording: the words on a page, in a message or in an
   error.

Sources: Kent Beck's Test Desiderata, Khorikov's four pillars, Crispin and
Gregory's agile testing quadrant 4.

## 2. Bad and good tests

The behavior is worth a test. The bad one checks how the code works; the good
one checks what someone sees.

### A search that reads the query plan (breaks 1, 2, 3, 7)

Bad:

```elixir
test "the shipped statement puts lexeme = ANY in an Index Cond" do
  seed_thoughts!(@tenant)
  plan = explain(@tenant, ShippedStatement.memory_search(), memory_params("run", 10))

  assert plan =~ ~r/Index Cond:[^\n]*lexeme = (ANY|\(unnest)/
  refute plan =~ ~r/Filter:[^\n]*lexeme = (ANY|\(unnest)/
end
```

A search that returns the wrong memories passes. Another plan for the same
rows fails. Using the index is speed, which the designer measures.

Good:

```elixir
test "a keyword search finds the memories with that word, and only those" do
  hit = add_memory(tenant, "zqfrobnicate the widget")
  _miss = add_memory(tenant, "ordinary running memory")

  assert ids(search(tenant, "zqfrobnicate")) == [hit.id]
end
```

### A cache that counts statements (breaks 1, 2, 3, 6)

Bad:

```elixir
test "the control plane is asked once, and the seal is asked every time", ctx do
  attach_control_statements()
  attach_tenant_statements()

  assert search(ctx.tenant) != []
  assert search(ctx.tenant) != []

  assert length(drain(:control)) == 1
  assert length(drain(:tenant)) >= 2
end
```

Fold two lookups into one statement and it fails with nothing broken. A search
that returns another account's memories passes, because it isn't empty.

Good:

```elixir
test "an account made root is treated as root on its very next search" do
  account = account_with_memory("zqxrootprobe")
  refute root?(search(account, "zqxrootprobe"))

  mark_root(account)

  assert root?(search(account, "zqxrootprobe"))
end

test "a search signed in as another account never returns this account's memories" do
  _mine = account_with_memory("zqxrootprobe")
  theirs = account_with_memory("something else")

  assert search(theirs, "zqxrootprobe") == []
end
```

## 3. Fold: the check belongs in a test that already exists

### Admins stay admins after a plan move

The new test:

```elixir
test "with a stopped billing owner the other active admins stay account admins", ctx do
  stop_access!(ctx.owner, ctx.account)
  assert :ok = TeamCompanyMove.record(ctx.sub, ctx.company, repo: Repo)

  assert active_admins(ctx.account) == [ctx.second_admin]
  assert role(ctx.member, ctx.account) == "member"
end
```

Fold into the older test in the same file that already makes the same move
with the billing owner stopped and checks the other admins. The only check it lacks is the member's role, so that one line
moves there, and this test is deleted:

```elixir
  assert role(ctx.member, ctx.account) == "member"
```

### The invite drawer shows the seat price

The new test:

```elixir
test "at a custom seat price of 0 the invite drawer names only the Code Indexer charge (#3842)", ctx do
  on_plan!(ctx.payer, "Team", stripe_code_indexer_seat_item_id: "si_ci_seat", override_per_seat_cents: 0)
  :ok = InviteSeats.sync(ctx.payer.org_id, repo: Repo)
  for _ <- 1..4, do: member!(ctx.payer, "member")

  assert has_element?(drawer!(ctx), "#invite-next-seat",
           "The next seat costs $10 a month for Code Indexer.")
end
```

Fold into the older test that already opens the drawer and checks it for the
other price cases. The zero seat price
becomes one more drawer state there, and the stand-alone test and its
duplicate setup are deleted.

## 4. Delete: something already covers it

Before any Delete, prove the cover by running it.
Break the code the test guards once, run the tests in that same area (the
test's folder or app, never the whole suite), and see what goes red.
If other tests go red too, the code is already covered elsewhere, and the test
can go. If only the test you want to delete goes red, it is the only thing
guarding that code, and it stays. Put the code back either way. Reading gets
this wrong: on one issue a worker named three covering tests, and none of them
reached the step.

This is the only time a worker breaks code on purpose.

What the run caught: a worker read the code and named three tests that covered
a step that splits a record into pieces. With the one delete in that step
broken so it removed only the record, never its pieces, those three tests and
66 other files in the area stayed green. Only the test up for deletion went
red, so it stayed, and its one check folded into an older test instead. And
the other way: a test of a seed stayed green with the seed broken, because it
read a test-only copy of the plan, so it never guarded the seed at all.

A Delete because a one-time job has finished has no code left to break. Say
so in the verdict instead of running anything.

### Covered by the migration that did the work

```elixir
test "no tinker_ table is left, and every bottega_ table is one an app in this build makes" do
  made = for path <- Roost.migrations(Repo), file <- Path.wildcard(...),
             [_, table] <- Regex.scan(@makes_table, File.read!(file)), do: String.downcase(table)

  %{rows: rows} = Repo.query!("SELECT c.relname FROM pg_class c ... LIKE 'tinker\\_%' OR ... 'bottega\\_%'")
  assert List.flatten(rows) -- made == []
end
```

Delete. The migration that drops these tables has its own test, which checks
on the migrated database that none of the old tables is left.

### A migration: covered by the runs that ship it

```elixir
test "the owner sees no row, and the migration's statements still rewrite every one that differs" do
  as_owner(fn ->
    results =
      for statement <- Migration.swap_statements(Migration.new_fold_sql()), into: %{} do
        {statement, Repo.query!(statement, [])}
      end

    assert results[Migration.refill_sql()].num_rows == 4
  end)
end
```

Delete. A migration is proven by the runs that ship it, never by a test. The
gate builds the test database by running every migration from nothing, which
proves it runs. The worker migrates a fresh restore of the large copy to its
branch and measures on it, which proves it moves real data right. Once it has
shipped, the test guards a finished one-time job: "a new environment runs it
on empty tables, where the refill touches nothing." The rule the migration
applied (here, folding accents) keeps its own test.

### A rule a migration added: covered by the same runs

```elixir
test "refuses a new publisher row in the login table" do
  assert_raise Postgrex.Error, ~r/engram_tenant_database_roles_role_kind_check/, fn ->
    Repo.query!(
      "INSERT INTO engram_tenant_database_roles (role_name, tenant_id, role_kind) VALUES ('engram_publisher_probe', $1, 'publisher')",
      [@tenant]
    )
  end
end
```

Delete. It checks that the database refuses a "publisher" row after the
migration that removed that kind of login, so it's a migration test. A rule a
migration adds to a table (a check, a key, a column that can't be empty) is
part of what the migration does, and the runs that ship it prove it. No
customer and no code path tries to save that row anyway.

### Covered by a test in the same file

```elixir
test "the running product schedules the five jobs through roost" do
  for job <- @billing_jobs, do: assert(job in Roost.jobs())
end
```

Delete. The test above it already checks every job:

```elixir
test "billing's registration lists the five jobs at today's times" do
  jobs = get_in(hosted(), [:roost, :apps, :kyroco_billing, :jobs])
  assert Enum.sort(jobs) == Enum.sort([@orphan_sweep | @billing_jobs])
end
```

### Covered by three tests that each check one link

```elixir
test "the scraped pool refusal series is the name the CloudWatch allowlist publishes" do
  start_supervised!(Reporter)
  :telemetry.execute([:engram, :mcp, :tool, :pool_refused], %{count: 1}, %{tool_name: "agent_capture", reason: :busy})
  scraped = Reporter.reporter_name() |> TelemetryMetricsPrometheus.Core.scrape() |> ...
  [selector] = Regex.run(~r/"(\^engram_mcp_tool_pool_refused_count\$)"/, File.read!(".../task_definitions.tf"), ...)

  assert Enum.any?(scraped, &Regex.match?(Regex.compile!(selector), &1))
end
```

Delete. Three tests already cover the chain: one checks a refused call sends
the event, one checks the counter is registered, and one checks the alarm's
allowlist names it. This test only joins the last two links, and that join is
the metrics library turning dots into underscores.

## 5. Find the tests that already exist

Do this before you write a scenario or a test.

1. Name the function that makes the decision, not the page or the AI tool that
   calls it. When the change is in another function, look for the tests of
   both. The test to extend may never call the function that changes.
2. Run `python3 ${CLAUDE_PLUGIN_ROOT}/hooks/project_fact.py --test-labels`. On
   `off`, go to step 4 and say nothing of labels. On `on`, this project labels
   its tests with the function each one checks, so ask for that function's
   tests, the way the project's own docs say. With Pluck, in Elixir, that is
   `mix pluck.tests "Shop.Cart.total/1"`, which runs no test.
3. When labels are on and no test is labeled for the function, nobody has
   looked yet. That never means nothing tests it. Go by the words the tool
   prints, not its exit code: Pluck exits 0 here. Then find the tests that
   call the function:
   - Search a recent map of the project first, when there is one. With Pluck,
     `mix pluck.itall` writes it to `_build/test/pluck_itall.txt`, one function
     and one test on each line. It is a snapshot: it misses tests that did not
     run and code changed since.
   - With no map, use step 4, or `mix pluck.callers "Shop.Cart.total/1"
     <folder>`. It runs the tests in that folder, and finding none there
     speaks only for that folder.

   Both commands run tests, so whoever writes an issue does not start them on a
   large project: the issue names the command as the worker's first step.
4. Find the tests that call the function with `code_locate` and `code_links`,
   and with a text search. The list may be incomplete, so say so: a code index
   misses a call made through a variable, and can name a test that never makes
   the call. Never write that no test covers something; write "None found",
   with where you looked.
5. Read each test before you say it proves something. A label shows the test
   runs the function, and a name shows what its writer meant. Neither shows
   that it checks the behavior.
