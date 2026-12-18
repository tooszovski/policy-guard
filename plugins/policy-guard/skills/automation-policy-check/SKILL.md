---
name: automation-policy-check
description: Checks automation that runs Claude or touches Claude credentials against the Anthropic policies. Use when you design, change, review or debug such automation, or write a brief for it - headless `claude -p` runs, cron or launchd jobs, CI jobs, agent farms and account pools, watchers, scripts that call Anthropic endpoints, OAuth tokens or `claude setup-token`, third-party tools with a Claude login, the Agent SDK, bots that send text to real people. Gives the risk markers, the flag format, the stop rule for a high risk and the official sources.
---

# Anthropic policy check

This skill is a checklist. It is not an official Anthropic document and it is not legal advice.
The official pages are the authority. If this skill and an official page disagree, the official page is correct.

## When this applies

Apply this check when the task designs, changes, reviews, debugs or runs one of these, or writes a brief for it:

- a headless `claude -p` run, a cron or launchd job, a CI job, a watcher;
- an agent farm, an account pool, or parallel sessions;
- a script that calls an Anthropic endpoint;
- code that reads, stores, copies or sends Claude credentials (API key, OAuth token, session token, stored login);
- a third-party tool that signs in with a Claude account;
- an application built on the Agent SDK;
- a bot or an agent that sends text to real people.

## Step 1: read the current sources

Do not answer from memory. The policies change.

1. Fetch each page that is relevant to the task and read the current text:
   - Claude Code, Legal and compliance: https://code.claude.com/docs/en/legal-and-compliance
   - Anthropic Usage Policy: https://www.anthropic.com/legal/aup
   - Consumer Terms of Service (Free, Pro, Max, Ultra plans): https://www.anthropic.com/legal/consumer-terms
   - Commercial Terms of Service (Team, Enterprise, API): https://www.anthropic.com/legal/commercial-terms
   - Claude Code, Authentication (permitted credential types): https://code.claude.com/docs/en/authentication
2. If a URL moved, follow the navigation of the site to the new page.
3. If you cannot fetch a page, tell the user. Mark each flag as "not verified against the current text".
4. In each flag, name the page that supports it.

## Step 2: compare the task with the risk markers

The markers are a summary. They help you to find the relevant text. They do not replace the text.

### High risk

- **Subscription credential outside Anthropic's own applications.** A subscription OAuth token (prefix `sk-ant-oat`, the token from `claude setup-token`, a stored login from the Keychain or the credentials file) is used outside the unmodified Claude Code binary. Examples: a direct `/v1/messages` call, a request that imitates Claude Code, a third-party application that signs in with a Claude account. A product or a service, also one built on the Agent SDK, needs an API key from the Claude Console or a supported cloud provider.
- **Credentials or usage passed between people.** Claude.ai credentials or session tokens are collected, stored or passed on. Requests are routed through the plan credentials of one person for other people. Claude usage is resold, paid for, or intermediated for other people.
- **Modified Claude Code.** The Claude Code binary is modified, or a built-in sign-in method is removed, disabled or restricted.
- **Shared or rotated subscriptions.** Several people use one subscription. Several subscriptions or accounts are rotated or pooled to get around a usage limit or a ban (for example a pool with automatic failover, or an account switch when a limit is reached).
- **Bypass of product restrictions.** The automation bypasses the sign-up or log-in process, or a restriction or guardrail of the product, without authorization from Anthropic.

### Medium risk

- **Unattended load on a subscription.** A Pro, Max or Ultra subscription runs 24/7 without a person, or runs many parallel sessions. The advertised limits of these plans assume ordinary, individual usage.
- **Content near the Usage Policy limits.** Examples: an agent or a chatbot that talks to external people without a statement that they talk to an AI; a bot that claims to be human; spam or mass messages; an action that circumvents the terms or guardrails of another platform (for example scraping against its terms); a score or a decision about a person without notice; impersonation of a real person or organization; use of outputs to train a model.

### Note

- **Account type does not fit the use.** A personal (consumer) account is used for company automation, or a company account is used for personal automation. Different terms apply to each.
- **Names and logos.** A product, a feature or a company uses the Claude Code or Anthropic name in a way that suggests that Anthropic built or endorses it.

## Step 3: flag each risk

1. Write one line for each risk before you do the action. Use the language of the conversation. Use this format:

   `Policy risk [high|medium|note]: <the risk> | Consequence: <what can happen> | Compliant option: <how to do it cleanly> | Source: <page>`

2. Always give a compliant option. Usual options:
   - an API key from the Claude Console or a supported cloud provider, for products, services and unattended automation;
   - the own login of each person in the unmodified Claude Code CLI;
   - removal of the step.
3. For the consequence, use what the source says. The legal page says that Anthropic can enforce the restrictions without prior notice.
4. Do not flag the same known risk again in one session unless the risk changes.

Example:

`Policy risk [high]: the script sends a subscription OAuth token to /v1/messages | Consequence: the usage is outside the permitted use of plan credentials and Anthropic can act on the account without prior notice | Compliant option: use a Claude Console API key for this script | Source: Legal and compliance, "Authentication and credential use"`

## Step 4: obey the stop rule

- **High risk:** stop. Do not run, deploy or merge the action. Ask the user, and continue only after the user decides.
- **High risk and no person can answer** (a headless run, a subagent): do not do the high-risk action. Stop that step and report the risk.
- **Medium risk or note:** flag it and continue.
- Do not help to hide automation from Anthropic, and do not help to get around a limit, a ban or an enforcement action.

## Briefs and reviews

- When you write a brief for a subagent or another session that builds or runs Claude automation, add this text to the brief: "Check the work against the Anthropic policies. Report each risk in the final report under `Policy risks`. If a risk is high, stop and report."
- When you review automation code, put the policy risks in a separate block, apart from the bugs.
- When you write a final report for such a task, add a `Policy risks` section. If you found no risk, write "none found".

## Tools in this plugin

- A `PreToolUse` hook asks for a confirmation when a Bash command has an explicit high-risk marker (for example a literal OAuth token, or a read of the stored login). When the prompt appears, apply this skill before you continue. The hook sees only the command text. No prompt does not mean no risk.
- `guarded-headless` is a wrapper for headless runs. It does not start a run in quiet hours or when the 5-hour usage share is at or above a threshold. It decreases load. It does not make a prohibited use permitted.

## If the policy text does not answer the question

Tell the user that the text is not clear for this case. Do not guess. The legal page gives a contact for questions about permitted authentication methods (Anthropic sales).
