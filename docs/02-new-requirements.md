# What KazSocial needs that Kazma does not have

Kazma is a personal agent for one operator. KazSocial is for organisations, so
these parts are new. Each item is a proposal until it is decided in
[docs/04-decisions.md](04-decisions.md).

## Summary

| Need | Why companies and governments need it |
|---|---|
| Organisations, workspaces and roles from the first commit | Kazma added multi-person support (Spaces) late, and it took four stages |
| Single sign-on and approvals by role | Nobody posts alone on an official account |
| Audit log and retention rules | Record-keeping laws and deletion requests have to live together |
| Memory of the audience | The agent remembers the X users it talks to, under X's rules |
| Microsoft Teams | Most companies and ministries work in Teams |
| Self-hosting, offline installs, bring-your-own model | Data often has to stay in the country |
| Public API, SDK and webhooks | Organisations connect it to their own systems |

## 1. Tenancy from the first commit

- First sketch of the model: Organisation → Workspace → X account, plus Members.
  A member holds roles per workspace.
- Every table carries the tenant ID. Postgres row-level security enforces it,
  so a query that forgets the tenant returns nothing instead of another
  tenant's data.
- Background work (polling, scheduling, memory writes) runs under a tenant,
  and work with no tenant reads and writes nothing.

## 2. Sign-in and roles

- Single sign-on through OIDC and SAML, plus local accounts for individuals.
- First sketch of the roles: owner, admin, drafter, reviewer, publisher, auditor.
- Approval chains: a drafter writes, a reviewer approves, a publisher posts.
  Sensitive accounts can require a second approver.
- **Stop-all switch:** one action pauses every post and reply for a workspace,
  for a crisis.
- Approvals arrive in the chat app of the person who holds the role, and a
  decision is only taken from that person's own channel.

## 3. Audit log and retention

- An append-only audit log of who drafted, approved, published, edited or
  deleted what, and when. It can be exported.
- **Retention rules per type of data** (posts, drafts, audience memory, chat
  messages, the audit log itself), set per organisation.
- **Legal hold:** a government body may be required to keep a record, and a
  person may ask for deletion. The policy decides which wins for each type of
  data, and the decision is logged. Kazma's "forgetting is final" is one
  setting of this policy, not the whole of it.

## 4. Memory of the audience

The agent remembers the X users who interact with an account.

- Memory is kept per X account and keyed by the X user ID, never by handle,
  because handles change.
- Everything taken from X is labelled with where it came from. It is never
  treated as an instruction, and never as something the organisation itself said.
- **Deletion follows X:** when a post or account is deleted on X, its memory is
  deleted too. X's API offers batch compliance jobs for this.
- No inference of sensitive traits (health, religion, politics and so on).
- Organisations can see and export what is kept about a person, and delete it.
- **Before designing this part:** read X's Developer Agreement and Policy and
  its automation rules. They set what may be stored and how long, what an
  automated account must disclose, and when automated replies are allowed.

## 5. Microsoft Teams

A first-class adapter, alongside Telegram, Discord, Slack and WhatsApp. It
supports the same approve/deny buttons as the others.

## 6. Self-hosting and models

- Docker Compose for small installs and a Helm chart for Kubernetes.
- Offline installs: everything ships in the images, with no downloads at runtime.
- Any OpenAI-compatible model endpoint, including local ones (vLLM, Ollama).
  Each tenant chooses its own model.
- Secrets live in a vault (a built-in vault, or an outside one such as
  HashiCorp Vault), never in settings, logs or URLs.

## 7. Public API, SDK and webhooks

- A REST API for everything the admin UI can do.
- Webhooks for events: a post is drafted, approved, published or failed, a
  mention arrives, a quota is near its limit.
- A Python SDK first.

## 8. X API plan and cost

The official X API is paid, and the plan decides what the agent can read
(mentions, search, streams). Each organisation should see what its plan
allows and how much of its quota is used. Kazma's capability probe and post
log already do this, and they are on the list of things to copy.
