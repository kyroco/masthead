# Writing tests: principles and examples

## 1. The principles

These are the only testing principles. If another file disagrees with one of them, follow the principle.

**0. Look for an existing test first**

Before you write a test, look for one that already covers the same behavior. If you find one, change it so that it also covers your change, instead of writing a second test beside it. If it already proves what you need, write nothing.

* **Good:** A plan gets a new price, and I add that price to the test that already checks prices.
* **Bad:** A plan gets a new price, and I write a second price test beside the first one.

**1. Check that we met the functionality**

A test checks that we met the functionality: a result, the rows returned, who can do what (permission), whether it was passed or refused. A test does not check how the code gets there.

Each test asks one question. It checks either who is allowed to do something or whether the feature works, and never both.

* **Good:** I log in to a page, and it takes me to the dashboard.
* **Bad:** I log in to a page, it takes me to the dashboard, and I see the user name next to the word Dashboard.
* **Good:** I log in with the wrong password, and I see a message telling me what's wrong.
* **Bad:** I log in with the wrong password, and I see a message that says "sorry you have the wrong password."

**2. Rewriting the code must not break a test**

When someone rewrites the code and the product still does the same thing, every test should still pass. If a test fails after a rewrite like that, it was checking how the code is written and not what the product does.

* **Good:** The test checks that a search returns the memories that contain the word. The search code is rewritten, and the test still passes.
* **Bad:** The test checks that a search asks the database twice. Someone combines the two requests into one, and the test fails even though the search still works.

**3. A test fails only when the product stops doing its job**

A test should fail only when something the product must do has stopped working. This includes work that a customer never sees, such as turning a saved memory into a form that search can use.

* **Good:** The embedder throws errors, and the test checks that the memory is still saved and that the failure is recorded.
* **Bad:** The embedder throws errors, and the test checks that an error is thrown on the log line.

**4. Mock outside services, not our own code**

A mock is a stand-in that gives the test a fixed answer in place of a real part of the system. In Elixir, write a behavior for the outside service. A behavior is a list of the functions that the service's client must have. The real client follows it, and so does a mock made with Mox or Hammox, so the test can use the mock in place of the real client. Do not use a library such as `:meck` or `Mock`, which replaces a module for every test that is running. That breaks tests that run at the same time, and it makes it easy to replace the code you are testing by accident.

For example, a Billing module adds up a total and charges the customer through Stripe. The test runs the real Billing module and mocks only the Stripe client.

* **Good:** The test runs the real Billing module with a mocked Stripe client, and checks that the customer is charged the right total.
* **Bad:** The test mocks Billing so that it answers "charged," and the test passes even when the total is wrong.
* **Good:** The test mocks the embedder so that it throws an error, and checks that the memory is still saved in a real database.
* **Bad:** The test mocks the delete so that it always answers "deleted," and the test passes even though the real delete crashes.

**5. A test gives the same answer every time**

A test must give the same answer every time it runs on the same code. It must not wait for time to pass (no timers), depend on today's date, or expect rows in an order that the code does not promise.

* **Good:** The test creates an invite that expired yesterday, and checks that the invite is refused.
* **Bad:** The test creates an invite, waits two seconds for it to expire, and then tries to use it.

**6. A failing test tells you what broke**

The name of a test says what the product should do. When the test fails, a person should know what broke from its name and its failure message, without opening the code.

* **Good:** The test named "a removed person cannot open the workspace" fails, so I know that a removed person can still get in.
* **Bad:** The test named "workspace test 2" fails with "expected true, got false," so I have to read the code to find out what broke.

**7. A test does not measure speed**

A test does not measure how fast something is, or how the database finds its rows. The database designer measures both separately, on a large copy of the data.

* **Good:** The test checks that a search returns the right memories.
* **Bad:** The test checks that a search finishes in 200 milliseconds.

**8. A test never checks words**

A test never checks the words that a person reads. This is true for a page, an email, an error message and a document. We change words often, and changing them does not break the product.

When it matters that a message appeared, check for the message by its id and do not read its text. Comparing the words on a page with the database or with the code is still checking words. A test may check a name or a number only when that is the result the test is about, such as the memory that a search found.

* **Good:** I remove a person from a workspace, and the test checks that they can no longer open it.
* **Bad:** I remove a person from a workspace, and the test checks that the page says "1 person removed."
* **Bad:** The test checks that the table on a docs page matches the numbers in the database.

## 2. Bad and good tests

The behavior is worth a test. The bad one checks how the code works; the good
one checks what the product does.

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
