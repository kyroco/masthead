#!/usr/bin/env python3
"""Put Masthead's batch run into a repository and lock its main to it.

Run by /masthead:setup, each part only after the person's yes:

    batch.py write        write the starter file, .github/workflows/masthead-batch.yml
    batch.py landing      make the landing branch from main, when it is missing
    batch.py environment  make the masthead-batch environment, open to `landing` only
    batch.py lock --app-id N   lock main: only the batch App may update, force-push or delete it;
                               refused until landing holds the starter and the environment both secrets
    batch.py check [--app-id N]   say, as JSON, which parts are in place and whether to offer the batch run; changes nothing
    batch.py steps        print the click-by-click GitHub App steps, with the repository filled in

Every command takes [--root DIR] (the repository's checkout) and
[--repo OWNER/NAME] (else `gh repo view` names it).

The App key lives as two secrets of the masthead-batch environment. GitHub
hands an environment's secrets only to a job that names the environment, and
the environment lets only `landing` use it, so the move job of the batch run is the one workflow that
can read the key: not the repository's own Gate, not a workflow on any other
branch (scenario 5, SEC-270-2). A person stores the
two secrets; no session may (`gh secret set` is refused by Masthead's gates).

The batch run itself lives in kyroco/masthead (references/batch-run.md).
"""
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gate  # noqa: E402
import project_fact  # noqa: E402  (gate.py puts hooks/ on the path)

PLUGIN = os.path.dirname(os.path.dirname(HERE))
STARTER_PATH = project_fact.STARTER_FILE  # project_fact.ships reads the same file
ENVIRONMENT = "masthead-batch"
LANDING = "landing"
# The branches whose batch run may move main: the pile, landing.
PILES = (LANDING,)
MAIN = "refs/heads/main"
RULESET = "Masthead batch: only the batch run moves main"
SECRETS = ("BATCH_APP_ID", "BATCH_APP_PRIVATE_KEY")
KEY = "BATCH_APP_PRIVATE_KEY"
# The click-by-click steps `batch.py steps` prints, with OWNER/REPO replaced by the repository.
APP_STEPS = """\
## Set up the batch run's GitHub App

You need to be an owner of the organization that owns the repository. Each
button below is named as GitHub shows it.

Register the App:

1. On GitHub, click your profile picture in the upper-right corner, click
   **Your organizations**, then click **Settings** to the right of the
   organization.
2. In the left sidebar, near the bottom, click **Developer settings**, then
   **GitHub Apps**.
3. Click **New GitHub App**.
4. Under **GitHub App name**, type a name of 34 characters or fewer that no
   one on GitHub uses yet, such as `acme-batch`.
5. Under **Homepage URL**, paste any address of yours, such as the
   organization's website. GitHub only needs a link.
6. Under **Webhook**, untick **Active**. The App needs no events.
7. Under **Permissions**, open **Repository permissions**. Set **Contents** to
   **Read and write** and **Workflows** to **Read and write**. Leave the rest
   at **No access**; GitHub sets Metadata to read-only by itself. Workflows is
   needed because a batch can carry a change to a workflow file, and GitHub
   refuses such a push without it.
8. Under **Where can this GitHub App be installed?**, choose
   **Only on this account**.
9. Click **Create GitHub App**.

Copy the App ID:

10. The App's page opens. Near the top, under **About**, copy the number next
    to **App ID**, such as `5832645`. It is not a secret; setup asks you for
    it. The Client ID beside it is a different thing; do not use it.

Make the private key:

11. On the same page, in the left sidebar, click **Credentials**, then
    **Key pairs**, then **New key**. If you left the page, go back to
    **Developer settings**, **GitHub Apps**, and click **Edit** next to the
    App first. On older GitHub pages the button is **Generate a private key**,
    under **Private keys** at the bottom of the App's page.
12. Your browser saves a file ending in `.private-key.pem` to your Downloads
    folder. It downloads once, when the key is made, and GitHub keeps no copy,
    so move it somewhere safe outside every repository. The install below does
    not ask for it. If you lose it, make a new key the same way; the App can
    hold several at once. Store the new key in every repository that uses the
    App before you delete the old key under **Key pairs**: each of those
    repositories still moves main with the old one until then. To see which
    repositories use it, open the App's **Configure** page (steps 15 to 17
    below) and read the list under **Repository access**. Run the second
    command below once for each of them, with its name after `--repo`.

Install the App:

13. In the App's left sidebar, click **Install App**, then click **Install**
    next to your organization.
14. Choose **Only select repositories** and pick this repository from the
    **Select repositories** list. Click **Install**. Install it only on the
    repositories that chose the batch run: the App can move main in every
    repository it is installed on.

Add this repository to an App you already have:

One batch App serves the whole organization. For each further repository that
chooses the batch run, skip the steps above and do these instead, then store
the two secrets below in that repository too, with the same App ID and the
same `.pem` file. If no one has the `.pem` file any more, make a new key as
step 11 says and follow step 12: the new key goes into every repository that
uses the App before you delete the old one.

15. Click your profile picture, click **Your organizations**, then click
    **Settings** to the right of the organization.
16. In the left sidebar, under **Third-party Access**, click **GitHub Apps**.
17. Next to the batch App, click **Configure**.
18. Under **Repository access**, keep **Only select repositories**, open the
    **Select repositories** list, and add this repository. Click **Save**.

Store the two secrets, after setup has made the `masthead-batch` environment.
Run these in a terminal, with your App ID and the path to your `.pem` file:

```
gh secret set BATCH_APP_ID --env masthead-batch --repo OWNER/REPO --body 5832645
gh secret set BATCH_APP_PRIVATE_KEY --env masthead-batch --repo OWNER/REPO < ~/keys/acme-batch.private-key.pem
```

Keep the two only on the environment. As a repository or organization secret
the key would reach every workflow on every branch, the Gate included, and
any of them could move main with it. Once the secrets are in and the starter
file is on `landing`, tell setup, and it locks main.
"""


class GitHubError(Exception):
    pass


def gh_api(*args, body=None):
    """One `gh api` call: its parsed answer, or GitHubError with what gh said."""
    cmd = ["gh", "api", *args]
    if body is not None:
        cmd += ["--input", "-"]
    try:
        proc = subprocess.run(cmd, input=json.dumps(body) if body is not None else None,
                              capture_output=True, text=True)
    except OSError as error:
        raise GitHubError("gh could not run: {}".format(error))
    if proc.returncode != 0:
        raise GitHubError((proc.stderr or proc.stdout).strip() or "gh exited {}".format(proc.returncode))
    return json.loads(proc.stdout) if proc.stdout.strip() else None


def not_found(error):
    return "HTTP 404" in str(error)


def repository(top, given):
    if given:
        name = given
    else:
        proc = subprocess.run(["gh", "repo", "view", "--json", "nameWithOwner", "--jq", ".nameWithOwner"],
                              cwd=top, capture_output=True, text=True)
        if proc.returncode != 0:
            raise GitHubError("gh could not tell which GitHub repository this is: " + proc.stderr.strip())
        name = proc.stdout.strip()
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", name):
        raise GitHubError("'{}' is not an OWNER/NAME repository.".format(name))
    return name


# ---- the starter file ------------------------------------------------------

def unsafe(top, rel):
    """Why `rel` cannot be written safely in `top`, or None: no link anywhere on the way (SEC-1)."""
    path = top
    parts = rel.split("/")
    for i, part in enumerate(parts):
        path = os.path.join(path, part)
        last = i == len(parts) - 1
        if os.path.islink(path):
            return "{} is a link, so nothing was written through it.".format("/".join(parts[:i + 1]))
        if os.path.lexists(path) and (os.path.isdir(path) if last else not os.path.isdir(path)):
            return "{} is not a plain {}, so nothing was written.".format(
                "/".join(parts[:i + 1]), "file" if last else "folder")
    return None


def write(top):
    text, error = gate.starter(top)
    if error:
        return None, error
    why = unsafe(top, STARTER_PATH)
    if why:
        return None, why
    os.makedirs(os.path.join(top, os.path.dirname(STARTER_PATH)), exist_ok=True)
    path = os.path.join(top, STARTER_PATH)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0), 0o644)
    except OSError as error:
        return None, "{} could not be written: {}".format(STARTER_PATH, error)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(text)
    return STARTER_PATH, None


# ---- GitHub: landing, the environment, the lock ------------------------------

def landing(repo):
    try:
        gh_api("repos/{}/git/ref/heads/{}".format(repo, LANDING))
        return "The landing branch is already there; it was left where it is."
    except GitHubError as error:
        if not not_found(error):
            raise
    main = gh_api("repos/{}/git/ref/heads/main".format(repo))
    sha = main["object"]["sha"]
    gh_api("-X", "POST", "repos/{}/git/refs".format(repo), body={"ref": "refs/heads/" + LANDING, "sha": sha})
    return "Made the landing branch at main's commit {}.".format(sha[:12])


def policies(repo):
    found = gh_api("repos/{}/environments/{}/deployment-branch-policies?per_page=100".format(repo, ENVIRONMENT))
    return (found or {}).get("branch_policies", [])


def pile_rule(policy):
    """The pile a rule opens the environment to, or None when it opens it to anything else."""
    if policy.get("type", "branch") == "branch" and policy.get("name") in PILES:
        return policy.get("name")
    return None


def environment(repo):
    gh_api("-X", "PUT", "repos/{}/environments/{}".format(repo, ENVIRONMENT),
           body={"deployment_branch_policy": {"protected_branches": False, "custom_branch_policies": True}})
    have = set()
    for policy in policies(repo):
        pile = pile_rule(policy)
        if pile and pile not in have:
            have.add(pile)
            continue
        # Any other rule lets another branch or a tag read the App key.
        gh_api("-X", "DELETE", "repos/{}/environments/{}/deployment-branch-policies/{}".format(
            repo, ENVIRONMENT, policy["id"]))
    for pile in PILES:
        if pile not in have:
            gh_api("-X", "POST", "repos/{}/environments/{}/deployment-branch-policies".format(repo, ENVIRONMENT),
                   body={"name": pile, "type": "branch"})
    return "The {} environment is open to the landing branch only.".format(ENVIRONMENT)


def app_bypass(app_id):
    return [{"actor_id": int(app_id), "actor_type": "Integration", "bypass_mode": "always"}]


def ruleset_body(app_id):
    return {
        "name": RULESET,
        "target": "branch",
        "enforcement": "active",
        "conditions": {"ref_name": {"include": [MAIN], "exclude": []}},
        "rules": [{"type": "update"}, {"type": "non_fast_forward"}, {"type": "deletion"}],
        "bypass_actors": app_bypass(app_id),
    }


def own_ruleset(repo):
    listed = gh_api("repos/{}/rulesets?includes_parents=false&per_page=100".format(repo)) or []
    mine = [r for r in listed if r.get("name") == RULESET]
    return mine[0] if mine else None


def landed_starter(repo):
    """The starter file as the landing branch holds it on GitHub, or None when it holds none."""
    import base64
    try:
        found = gh_api("repos/{}/contents/{}?ref={}".format(repo, STARTER_PATH, LANDING))
    except GitHubError as error:
        if not_found(error):
            return None
        raise
    return base64.b64decode(found.get("content", "")).decode("utf-8", "replace")


def environment_secrets(repo):
    listed = gh_api("repos/{}/environments/{}/secrets?per_page=100".format(repo, ENVIRONMENT))
    return {s.get("name") for s in (listed or {}).get("secrets", [])}


def lock_refusal(top, repo):
    """Why main must not be locked yet, or None. A lock with nothing able to move main would freeze it (F2)."""
    want, error = gate.starter(top)
    if error:
        return error
    have = landed_starter(repo)
    if have is None:
        return ("The landing branch on GitHub does not hold {} yet. Commit it with .claude/gate.json and land it on "
                "landing first; locking main before that would leave nothing able to move it.").format(STARTER_PATH)
    if have != want:
        return ("The starter file on the landing branch differs from what setup writes for the stored Gate. Run "
                "batch.py write, land the file, then lock main.")
    try:
        names = environment_secrets(repo)
    except GitHubError as error:
        if not not_found(error):
            raise
        names = set()
    gone = [s for s in SECRETS if s not in names]
    if gone:
        return ("The {} environment lacks {}, so the batch run could not move main. The person stores them first "
                "(batch.py steps gives the commands).").format(ENVIRONMENT, " and ".join(gone))
    return None


def lock(repo, app_id):
    mine = own_ruleset(repo)
    if mine:
        gh_api("-X", "PUT", "repos/{}/rulesets/{}".format(repo, mine["id"]), body=ruleset_body(app_id))
        return "Updated the ruleset on main: only the batch App ({}) may move it.".format(app_id)
    gh_api("-X", "POST", "repos/{}/rulesets".format(repo), body=ruleset_body(app_id))
    return "Locked main: only the batch App ({}) may move it.".format(app_id)


# ---- check: what is in place, read only -------------------------------------

def guards_main(ruleset):
    names = (ruleset.get("conditions") or {}).get("ref_name") or {}
    include = names.get("include") or []
    exclude = names.get("exclude") or []
    hits = {MAIN, "~DEFAULT_BRANCH", "~ALL", "main", "refs/heads/*", "refs/heads/**", "*", "**"}
    return bool(set(include) & hits) and not set(exclude) & {MAIN, "~DEFAULT_BRANCH", "main"}


def lets_app_through(ruleset, app_id):
    for actor in ruleset.get("bypass_actors") or []:
        if actor.get("actor_type") == "Integration" and actor.get("bypass_mode") == "always" and \
                (app_id is None or str(actor.get("actor_id")) == str(app_id)):
            return True
    return False


def check(top, repo, app_id):
    found = []

    def part(name, ok, say):
        found.append({"part": name, "ok": bool(ok), "say": say})

    want, error = gate.starter(top)
    have = project_fact.read_repo_file(top, STARTER_PATH, limit=1024 * 1024)
    if error:
        part("starter file", False, error)
    elif have is None:
        part("starter file", False, "{} is not there. Run batch.py write, then commit it.".format(STARTER_PATH))
    elif have != want:
        part("starter file", False, "{} differs from what setup writes for the stored Gate. Run batch.py write again.".format(
            STARTER_PATH))
    else:
        part("starter file", True, "{} runs the stored Gate.".format(STARTER_PATH))

    def ask(name, call, missing_say):
        try:
            return call()
        except GitHubError as e:
            part(name, False, missing_say if not_found(e) else "GitHub did not answer: {}".format(e))
            return None

    if ask("landing branch", lambda: gh_api("repos/{}/git/ref/heads/{}".format(repo, LANDING)),
           "There is no landing branch. Run batch.py landing.") is not None:
        part("landing branch", True, "The landing branch is there.")

    env = ask("environment", lambda: gh_api("repos/{}/environments/{}".format(repo, ENVIRONMENT)),
              "There is no {} environment. Run batch.py environment.".format(ENVIRONMENT))
    rules = []
    if env is not None:
        policy = env.get("deployment_branch_policy") or {}
        rules = ask("environment", lambda: policies(repo), "") if policy.get("custom_branch_policies") else []
        if rules is not None:
            custom = policy.get("custom_branch_policies") and not policy.get("protected_branches")
            opened = [pile_rule(r) for r in rules]
            only = bool(custom and None not in opened and sorted(opened) == sorted(PILES))
            if only:
                say = "Only the landing branch may use the {} environment.".format(ENVIRONMENT)
            elif custom and not opened:
                say = ("No branch may use the {} environment, so the batch run could not move main. Run batch.py "
                       "environment.".format(ENVIRONMENT))
            else:
                say = ("Branches other than landing may use the {} environment, so they could read the "
                       "App key. Run batch.py environment.".format(ENVIRONMENT))
            part("environment", only, say)

    if env is None:
        part("key in the environment", False, "There is no {} environment to hold the App's secrets.".format(ENVIRONMENT))
    else:
        listed = ask("key in the environment",
                     lambda: gh_api("repos/{}/environments/{}/secrets?per_page=100".format(repo, ENVIRONMENT)), "")
        if listed is not None:
            names = {s.get("name") for s in listed.get("secrets", [])}
            gone = [s for s in SECRETS if s not in names]
            part("key in the environment", not gone,
                 "The {} environment holds {}.".format(ENVIRONMENT, " and ".join(SECRETS)) if not gone else
                 "The {} environment lacks {}. The person stores them; batch.py steps gives the commands.".format(
                     ENVIRONMENT, " and ".join(gone)))

    repo_names = ask("key nowhere else", lambda: gh_api("repos/{}/actions/secrets?per_page=100".format(repo)), "")
    org_names = ask("key nowhere else",
                    lambda: gh_api("repos/{}/actions/organization-secrets?per_page=100".format(repo)), "")
    if repo_names is not None and org_names is not None:
        where = []
        if KEY in {s.get("name") for s in repo_names.get("secrets", [])}:
            where.append("a repository secret")
        if KEY in {s.get("name") for s in org_names.get("secrets", [])}:
            where.append("an organization secret this repository can read")
        part("key nowhere else", not where,
             "The App key is in the environment only." if not where else
             "{} is also {}, so every workflow on every branch, the Gate too, can read it and move main. "
             "Delete it there, or stop sharing it with this repository.".format(KEY, " and ".join(where)))

    listed = ask("lock", lambda: gh_api("repos/{}/rulesets?includes_parents=true&per_page=100".format(repo)), "")
    if listed is not None:
        mine, others = None, []
        for summary in listed:
            if summary.get("target") not in (None, "branch") or summary.get("enforcement") != "active":
                if summary.get("name") != RULESET:
                    continue
            detail = ask("lock", lambda: gh_api("repos/{}/rulesets/{}".format(repo, summary["id"])), "")
            if detail is None:
                continue
            if detail.get("name") == RULESET and detail.get("source_type", "Repository") == "Repository":
                mine = detail
            elif guards_main(detail) and not lets_app_through(detail, app_id):
                others.append(detail.get("name", str(detail.get("id"))))
        if mine is None:
            part("lock", False, "Main is not locked to the batch run. Run batch.py lock --app-id N.")
        else:
            types = sorted(r.get("type") for r in mine.get("rules", []))
            actors = mine.get("bypass_actors") or []
            ok = mine.get("enforcement") == "active" and guards_main(mine) and \
                {"update", "non_fast_forward", "deletion"} <= set(types) and \
                len(actors) == 1 and lets_app_through(mine, app_id)
            part("lock", ok, "Main is locked: only the batch App may move it." if ok else
                 "The ruleset on main is not as setup makes it (active, on main, no update, force push or delete, "
                 "the batch App{} its only bypass). Run batch.py lock --app-id N.".format(
                     " " + str(app_id) if app_id else ""))
        try:
            gh_api("repos/{}/branches/main/protection".format(repo))
            others.append("classic branch protection")
        except GitHubError as e:
            if not not_found(e):
                others.append("classic branch protection (GitHub would not say: {})".format(e))
        part("other rules on main", not others,
             "Nothing else on main stops the batch App." if not others else
             "Also on main, and not letting the batch App through: {}. Main will not move until each lets the "
             "App through or stops guarding main.".format(", ".join(others)))
    return found


# The lock would let only the batch App move main, and then Landfall could land nothing.
LANDS_ON_MAIN = ("Landfall lands on main itself here (PROJECT_LANDFALL_BRANCH), so there is no batch run to set up, "
                 "and main must not be locked to the batch App.")


def offer(top, repo, found):
    """Whether setup should ask the batch run question here, and why not (F1, F4).

    Only a repository that lands through Landfall is asked: the lock lets only the batch App move main, and in any
    other repository workers open pull requests, which could then never merge (MAST-143)."""
    if not project_fact.landfall(top):
        return False, ("The batch run tests what Landfall lands on `landing`, and this repository does not land "
                       "through Landfall, so it keeps shipping the pull request way.")
    if project_fact.landfall_branch(top) == "main":
        return False, LANDS_ON_MAIN
    _, error = gate.starter(top)
    if error:
        return False, error
    try:
        owner = (gh_api("repos/{}".format(repo)) or {}).get("owner", {}).get("type")
    except GitHubError as e:
        return False, "GitHub would not say who owns {}: {}".format(repo, e)
    if owner != "Organization":
        return False, ("The batch run's GitHub App steps are for a repository an organization owns, and {} is on a "
                       "personal account, so it keeps shipping the way it does today.").format(repo)
    if all(p["ok"] for p in found):
        return False, "The batch run is already in place here."
    return True, ""


def steps(repo):
    return APP_STEPS.replace("OWNER/REPO", repo) if repo else APP_STEPS


# ---- the command line --------------------------------------------------------

def option(argv, name):
    if name not in argv:
        return argv, None
    i = argv.index(name)
    if i + 1 >= len(argv):
        raise SystemExit("{} needs a value".format(name))
    return argv[:i] + argv[i + 2:], argv[i + 1]


def main(argv):
    argv, root = option(argv, "--root")
    argv, given = option(argv, "--repo")
    argv, app_id = option(argv, "--app-id")
    # The repository setup was asked to set up (--root), else the one the shell is about (repo_root).
    try:
        top = project_fact.checkout_top(root) if root else project_fact.repo_root(None, os.getcwd())
    except project_fact.RepoUnclear as unclear:
        print(unclear, file=sys.stderr)
        return 2
    # A folder named with --root is the one the person asked to set up, so it is the session's. With none,
    # trust stays the workspace's (project_fact.trusted), so a clone the shell is in is not read.
    if root:
        os.environ["CLAUDE_PROJECT_DIR"] = top
    if app_id is not None and not re.fullmatch(r"[1-9][0-9]{0,11}", app_id):
        print("The App id is the number GitHub shows as App ID on the App's page, such as 5832645; '{}' is not one.".format(
            app_id), file=sys.stderr)
        return 2
    if argv in (["write"], ["landing"], ["environment"], ["lock"]) and project_fact.landfall_branch(top) == "main":
        print("Nothing was changed. " + LANDS_ON_MAIN, file=sys.stderr)
        return 1
    if argv == ["write"]:
        path, error = write(top)
        if error:
            print(error, file=sys.stderr)
            return 1
        print("Wrote {}. Commit it with .claude/gate.json; it runs once it is on the landing branch.".format(path))
        return 0
    if argv == ["steps"]:
        try:
            repo = repository(top, given)
        except GitHubError:
            repo = None
        sys.stdout.write(steps(repo))
        return 0
    if argv not in (["landing"], ["environment"], ["lock"], ["check"]):
        print(__doc__.strip().splitlines()[0], file=sys.stderr)
        print("usage: batch.py write | landing | environment | lock --app-id N | check [--app-id N] | steps"
              "  [--root DIR] [--repo OWNER/NAME]", file=sys.stderr)
        return 2
    if argv == ["lock"] and app_id is None:
        print("lock needs --app-id, the number GitHub shows as App ID on the batch App's page.", file=sys.stderr)
        return 2
    try:
        repo = repository(top, given)
        if argv == ["check"]:
            found = check(top, repo, app_id)
            ready = all(p["ok"] for p in found)
            ask, why = offer(top, repo, found)
            print(json.dumps({"repo": repo, "ready": ready, "offer": ask, "why": why, "parts": found}, indent=2))
            return 0 if ready else 1
        if argv == ["lock"]:
            why = lock_refusal(top, repo)
            if why:
                print("Main was not locked. " + why, file=sys.stderr)
                return 1
        print({"landing": lambda: landing(repo), "environment": lambda: environment(repo),
               "lock": lambda: lock(repo, app_id)}[argv[0]]())
        return 0
    except GitHubError as error:
        print("GitHub refused or could not be reached, so this step is not done: {}".format(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
