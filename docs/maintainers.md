# Maintain the public repository

[Contributor checks](../CONTRIBUTING.md) · [Security policy](../SECURITY.md) · [GitHub settings](https://github.com/balint-kocsis/agent-assurance-lab/settings)

## About and discovery

The following settings describe the runnable example. They are recommendations. Check the [repository home page](https://github.com/balint-kocsis/agent-assurance-lab) for the current values.

**Description**

> Offline evaluation of AI security agents. Replay synthetic evidence reviews, inspect citations and verify decisions with Python and Harbor.

**Topics**

`ai-agents` · `agent-evaluation` · `cybersecurity` · `reproducibility` · `synthetic-data` · `python` · `pydantic`

Use the gear beside **About** on the repository home page. Enter the description and [topics](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/classifying-your-repository-with-topics), then save. Leave the website field empty unless there is a maintained project site.

Alternatively, an administrator signed in to [GitHub CLI](https://cli.github.com/manual/gh_repo_edit) can apply these changes. Confirm the account and repository first. The edit replaces the description and adds topics, retaining any other topics.

```sh
gh auth status --hostname github.com
gh repo view balint-kocsis/agent-assurance-lab --json nameWithOwner,visibility,defaultBranchRef,description,repositoryTopics
gh repo edit balint-kocsis/agent-assurance-lab --description "Offline evaluation of AI security agents. Replay synthetic evidence reviews, inspect citations and verify decisions with Python and Harbor." --add-topic ai-agents --add-topic agent-evaluation --add-topic cybersecurity --add-topic reproducibility --add-topic synthetic-data --add-topic python --add-topic pydantic
gh repo view balint-kocsis/agent-assurance-lab --json description,repositoryTopics
```

## Settings to review

| Area | Recommended check |
| --- | --- |
| General | Keep `main` as the default branch and Issues available for synthetic reproductions. Keep the primary guides in version control |
| Templates | Open the [issue chooser](https://github.com/balint-kocsis/agent-assurance-lab/issues/new/choose) after merging. Check that the bug report and scenario proposal appear |
| Security | Check [private vulnerability reporting](https://docs.github.com/en/code-security/how-tos/report-and-fix-vulnerabilities/configure-vulnerability-reporting/configure-for-a-repository) and confirm a maintainer monitors it before directing reporters there |
| Pull requests | Review the diff and test evidence before merging. If adding [branch protection](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches), require only checks that actually run, and confirm a reviewer is available before requiring approvals |
| Actions | When adding CI, start with read-only repository contents and no secrets for public PRs. Verify both Windows and Linux runs before making them required |
| Licensing | Keep the current terms until the owner decides how to license both code and synthetic data |

## Refresh the source inventory

`SHA256SUMS` covers every tracked file except itself. Generate it from the staged Git blobs so Windows line endings in the working directory do not change the hashes. Review and stage only the intended paths first. From the repository root, start a Python 3.12 interpreter with `python` and paste the following snippet.

```python
from hashlib import sha256
from pathlib import Path
from subprocess import check_output

names = check_output(["git", "ls-files", "-z"]).decode("utf-8").split("\0")
rows = []
for name in sorted(names):
    if name and name != "SHA256SUMS":
        blob = check_output(["git", "show", f":{name}"])
        rows.append(f"{sha256(blob).hexdigest()}  {name}\n")

Path("SHA256SUMS").write_bytes("".join(rows).encode("utf-8"))
```

Stage `SHA256SUMS`, then run `git diff --cached --check` and review `git diff --cached --stat`. In a clean Linux checkout with LF line endings, verify with `sha256sum -c SHA256SUMS`. The inventory detects differences relative to a trusted revision. It does not authenticate the publisher.

## Before and after merge

1. Confirm the public origin, branch and working tree. Inspect every changed path, including hidden files. Exclude generated reports, local settings, credentials and unpublished evaluation data.
2. Run the [reproduction checks](../CONTRIBUTING.md#verify-the-checkout) and exercise any changed examples. Record observed results, skipped checks and platform limitations in the PR.
3. Check documentation links, security guidance and example claims. Keep research plans separate from measured results.
4. After manual merge, confirm the public default branch contains the reviewed tree. Clone it in a fresh directory, verify the inventory and run the [quick start](../README.md#run-your-first-review).
