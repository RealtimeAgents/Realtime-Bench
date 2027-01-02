"""Review task proposals in Discussions and act on the maintainers' commands.

    proposals.py event               what the workflow runs, from GITHUB_EVENT_PATH
    proposals.py show FILE [ANSWER]  without a model or a comment: print the request for the proposal in
                                     FILE, or the comment that the model's answer in ANSWER becomes

One comment per proposal holds the review and is updated when the proposal changes.
"""

import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
CATEGORY = "Task Proposals"
API = "https://openrouter.ai/api/v1/chat/completions"
MODEL = "anthropic/claude-opus-5.6"
MAX_REVIEWS = 8  # automatic ones for one proposal; a maintainer's /review is always run
MARK = "realtime-bench-proposal-review"
BOT = "github-actions"
GUIDE = "https://github.com/RealtimeAgents/Realtime-Bench/blob/main/CONTRIBUTING.md"
APPROVED, DECLINED = "proposal: approved", "proposal: declined"
ICONS = {"Good to build": "🟢", "Promising, revise first": "🟡", "Already covered": "🔵", "Needs rework": "🔴"}

TEXT = {"type": "string"}
LIST = {"type": "array", "items": TEXT}
FIELDS = {
    "verdict": {"type": "string", "enum": list(ICONS)},
    "reason": TEXT,
    "duplicate": {"type": "boolean"},
    "duplicate_of": TEXT,
    "domain": {"type": "string", "enum": ["Work", "Life", "Play"]},
    "subdomain": TEXT,
    "domain_check": {"type": "string", "enum": ["fits", "does not fit", "missing"]},
    "domain_note": TEXT,
    "abilities": LIST,
    "works": TEXT,
    "must_change": LIST,
    "worth_improving": LIST,
    "questions": LIST,
}
SCHEMA = {"type": "object", "properties": FIELDS, "required": list(FIELDS), "additionalProperties": False}


# --- GitHub ---------------------------------------------------------------------------------------


def graphql(query, **variables):
    body = json.dumps({"query": query, "variables": variables})
    done = subprocess.run(["gh", "api", "graphql", "--input", "-"], input=body, capture_output=True, text=True)
    if done.returncode:
        raise RuntimeError(done.stderr.strip() or done.stdout.strip())
    return json.loads(done.stdout)["data"]


def pages(query, path, **variables):
    """Every node of a paged connection; `path` leads to it in the answer."""
    after = None
    while True:
        found = graphql(query, after=after, **variables)
        for key in path:
            found = found[key]
        yield from found["nodes"]
        if not found["pageInfo"]["hasNextPage"]:
            return
        after = found["pageInfo"]["endCursor"]


def comments(discussion):
    query = """query($id: ID!, $after: String) { node(id: $id) { ... on Discussion {
      comments(first: 100, after: $after) { nodes { id body author { login } }
      pageInfo { hasNextPage endCursor } } } } }"""
    return pages(query, ["node", "comments"], id=discussion)


def other_proposals(owner, name, number):
    query = """query($owner: String!, $name: String!, $after: String) { repository(owner: $owner, name: $name) {
      discussions(first: 50, after: $after) { nodes { number title url body closed category { name } }
      pageInfo { hasNextPage endCursor } } } }"""
    found = pages(query, ["repository", "discussions"], owner=owner, name=name)
    return [d for d in found if d["category"]["name"] == CATEGORY and d["number"] != number]


def post(discussion, body):
    graphql(
        """mutation($id: ID!, $body: String!) { addDiscussionComment(input: {discussionId: $id, body: $body}) {
        comment { id } } }""",
        id=discussion,
        body=body,
    )


def update(comment, body):
    graphql(
        """mutation($id: ID!, $body: String!) { updateDiscussionComment(input: {commentId: $id, body: $body}) {
        comment { id } } }""",
        id=comment,
        body=body,
    )


def react(subject, content):
    graphql(
        """mutation($id: ID!, $content: ReactionContent!) { addReaction(input: {subjectId: $id, content: $content}) {
        reaction { content } } }""",
        id=subject,
        content=content,
    )


def set_label(owner, name, discussion, wanted, unwanted):
    query = """query($owner: String!, $name: String!, $label: String!) { repository(owner: $owner, name: $name) {
      label(name: $label) { id } } }"""
    for label, change in ((wanted, "addLabelsToLabelable"), (unwanted, "removeLabelsFromLabelable")):
        found = graphql(query, owner=owner, name=name, label=label)["repository"]["label"]
        if not found:
            print(f"::warning::the repository has no label '{label}'")
            continue
        graphql(
            f"""mutation($id: ID!, $labels: [ID!]!) {{ {change}(input: {{labelableId: $id, labelIds: $labels}}) {{
            clientMutationId }} }}""",
            id=discussion,
            labels=[found["id"]],
        )


def may_decide(repo, login):
    done = subprocess.run(
        ["gh", "api", f"repos/{repo}/collaborators/{login}/permission", "--jq", ".permission"],
        capture_output=True,
        text=True,
    )
    return done.returncode == 0 and done.stdout.strip() in ("admin", "write")


# --- The review -----------------------------------------------------------------------------------


def request(title, body, others):
    """The message to the model. What outsiders wrote cannot close its own tag."""

    def tag(name, text):
        text = re.sub(r"<(/?)(guide|public_tasks|proposals|proposal)>", r"(\1\2)", text)
        return f"<{name}>\n{text}\n</{name}>"

    tasks = [(ROOT / "docs/public_tasks.md").read_text()]
    for path in sorted(ROOT.glob("realtime_tasks/*/*/instruction.md")):
        tasks.append(f"## {path.parent.name}\n\n{path.read_text()}")
    rows = []
    for d in others:
        state = "closed" if d["closed"] else "open"
        rows.append(f"## #{d['number']} {d['title']} ({state})\n{d['url']}\n\n{d['body']}")
    return "\n\n".join(
        [
            tag("guide", (ROOT / "CONTRIBUTING.md").read_text()),
            tag("public_tasks", "\n\n".join(tasks)),
            tag("proposals", "\n\n".join(rows) or "There are no other proposals yet."),
            tag("proposal", f"# {title}\n\n{body}"),
        ]
    )


def ask(text):
    """The model's review, through OpenRouter and from the model's own maker only."""
    body = {
        "model": MODEL,
        "provider": {"only": ["anthropic"], "allow_fallbacks": False, "require_parameters": True},
        "max_tokens": 32000,
        "reasoning": {"effort": "high"},
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "review", "strict": True, "schema": SCHEMA},
        },
        "messages": [
            {"role": "system", "content": (HERE / "prompt.md").read_text()},
            {"role": "user", "content": text},
        ],
    }
    headers = {"Authorization": f"Bearer {os.environ['OPENROUTER_API_KEY']}", "Content-Type": "application/json"}
    call = urllib.request.Request(API, json.dumps(body).encode(), headers)
    for wait in (10, 30, None):
        try:
            with urllib.request.urlopen(call, timeout=240) as response:
                answer = json.load(response)
            error = answer.get("error")
        except urllib.error.HTTPError as e:
            error = {"code": e.code, "message": e.read().decode(errors="replace")[:500]}
        if not error:
            break
        if wait is None or error.get("code") not in (408, 429, 500, 502, 503, 529):
            raise RuntimeError(f"OpenRouter: {error.get('code')} {error.get('message')}")
        time.sleep(wait)
    choice = answer["choices"][0]
    if choice["finish_reason"] != "stop":
        raise RuntimeError(f"the model stopped with {choice['finish_reason']}")
    print(f"reviewed by {answer['model']} from {answer.get('provider')}, cost {answer.get('usage', {}).get('cost')} USD")
    return json.loads(choice["message"]["content"])


def clean(text):
    """Model text that notifies nobody and cannot pass for our own marks."""
    return re.sub(r"@(?=\w)", "@\u200b", text).replace("<", "&lt;").strip()


def render(review):
    r = {k: [clean(x) for x in v] if isinstance(v, list) else clean(str(v)) for k, v in review.items()}
    domain = f"{r['domain']} / {r['subdomain']}"
    if r["domain_check"] == "fits":
        domain += ", as proposed"
    else:
        why = f": {r['domain_note']}" if r["domain_note"] else ""
        lead = "none given" if r["domain_check"] == "missing" else "the one given does not fit"
        domain += f" ({lead}{why})"
    lines = [
        "## Proposal review",
        "",
        f"**Verdict:** {ICONS[review['verdict']]} **{r['verdict']}.** {r['reason']}",
    ]
    if review["duplicate"]:
        lines += ["", f"**Duplicate:** {r['duplicate_of']}"]
    lines += ["", f"**Domain:** {domain}"]
    if r["must_change"]:
        lines += ["", "**Must change**", ""] + [f"{i}. {x}" for i, x in enumerate(r["must_change"], 1)]
    lines += ["", "<details>", "<summary>Full review</summary>", "", f"**What works:** {r['works']}"]
    for title, key in (("Worth improving", "worth_improving"), ("Questions", "questions")):
        if r[key]:
            lines += ["", f"**{title}**", ""] + [f"- {x}" for x in r[key]]
    lines += ["", f"**Abilities it mainly tests:** {', '.join(r['abilities'])}", "", "</details>", ""]
    lines += [
        f"> 🤖 An automatic review by `{MODEL}`, as advice. The maintainers decide. Edit your proposal to get "
        f"a new review in this comment. [Guidelines]({GUIDE}#task-guidelines)"
    ]
    return "\n".join(lines)


def earlier_review(discussion):
    """Our comment on this discussion, with the version it reviewed and how many reviews there were."""
    for comment in comments(discussion):
        found = re.match(rf"<!-- {MARK} (\w+) (\d+) -->", comment["body"])
        if found and (comment["author"] or {}).get("login") == BOT:
            return comment["id"], found[1], int(found[2])
    return None, "", 0


def review(repo, discussion, asked):
    if not os.environ.get("OPENROUTER_API_KEY"):
        print("::warning::OPENROUTER_API_KEY is not set: no review")
        return
    title, body = discussion["title"], discussion["body"] or ""
    version = hashlib.sha256(f"{title}\n{body}".encode()).hexdigest()[:12]
    comment, reviewed, count = earlier_review(discussion["node_id"])
    if not asked and (version == reviewed or count >= MAX_REVIEWS):
        print(f"nothing to do: version {version}, {count} reviews so far")
        return
    owner, name = repo.split("/")
    answer = ask(request(title, body, other_proposals(owner, name, discussion["number"])))
    author = (discussion.get("user") or {}).get("login")
    hello = f"@{author}, thank you for the proposal.\n\n" if author else ""  # so that the author is notified
    text = f"<!-- {MARK} {version} {count + 1} -->\n{hello}{render(answer)}"
    if comment:
        update(comment, text)
    else:
        post(discussion["node_id"], text)


# --- The commands ---------------------------------------------------------------------------------


def command(body):
    """A command is the first line of a comment: (name, the rest of the comment)."""
    found = re.match(r"/(review|approve|decline)(?:[ \t]+|\r?\n|$)(.*)", body.strip(), re.S)
    return (found[1], found[2].strip()) if found else (None, "")


def decide(repo, discussion, name, note):
    owner, repository = repo.split("/")
    labels = (APPROVED, DECLINED) if name == "approve" else (DECLINED, APPROVED)
    set_label(owner, repository, discussion["node_id"], *labels)
    author = (discussion.get("user") or {}).get("login", "there")
    if name == "approve":
        text = (
            f"## ✅ Proposal approved\n\nHi @{author}, you are welcome to build this task.\n\n"
            f"1. Follow the [contributing guide]({GUIDE}#create-your-task).\n"
            "2. Validate it and hand it in with `tide submit`, which links this discussion in the pull request.\n\n"
            "The task itself is reviewed there; an approved idea is not yet an accepted task."
        )
    else:
        text = (
            f"## Proposal declined\n\nHi @{author}, thank you for the idea. We will not take this one as it is. "
            "You are welcome to reply here or to propose another."
        )
    if note:
        text += "\n\n" + "\n".join(f"> {line}" for line in note.splitlines())
    post(discussion["node_id"], text)


def event():
    data = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
    repo, discussion = data["repository"]["full_name"], data["discussion"]
    if discussion["category"]["name"] != CATEGORY:
        return
    if "comment" not in data:
        review(repo, discussion, asked=False)
        return
    comment = data["comment"]
    name, note = command(comment["body"])
    if not name:
        return
    if not may_decide(repo, comment["user"]["login"]):
        print(f"/{name} is for maintainers")
        return
    react(comment["node_id"], "EYES")
    if name == "review":
        review(repo, discussion, asked=True)
    else:
        decide(repo, discussion, name, note)


def main():
    if sys.argv[1:] == ["event"]:
        event()
    elif sys.argv[1:2] == ["show"] and len(sys.argv) == 3:
        title, _, body = Path(sys.argv[2]).read_text().partition("\n")
        print(request(title.lstrip("# "), body, []))
    elif sys.argv[1:2] == ["show"] and len(sys.argv) == 4:
        print(render(json.loads(Path(sys.argv[3]).read_text())))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
