# Changelog

All notable changes to Cloud Cost Controller Agent are listed here. Versions follow semantic versioning.

## v0.5.5

- Fixed: a saved answer from `.crew/` won over an option that you typed in its short form. Typing the start of an option now counts the same as typing it in full.

## v0.5.4

- Fixed: `first_wall.py` missed packages that stand on one line of `pyproject.toml`, such as `dependencies = ["openai", "resend"]`.
- Fixed: `first_wall.py` missed names in `.env` files that start with the prefix of Expo, Nuxt, Gatsby or Create React App, such as
  `EXPO_PUBLIC_SUPABASE_URL`.
- Fixed: `first_wall.py --config > limits.json` wrote a broken file when one `package.json` could not be read. That note goes to the
  screen now and not into the file.
- Fixed: `limits_guard.py` read "98 %" as 98 and "2.9 million" as 2.9 when a command printed a space there, so a full meter looked ok.
  Both are NOT READ now.
- Fixed: small amounts were rounded to whole numbers: 0.4 of 0.5 GB was shown as "0 of 0" and 3.20 USD as 3.
- Fixed: `meters.py openai` gave 0.00 for a report with no day in it. That is not read now.
- Fixed: `first_wall.py` needed many seconds for a file with thousands of empty lines.

## v0.5.3

- The public text no longer names specific AI tools: it says any AI assistant or agent.
- The checks on GitHub also run on Python 3.9, the Python that comes with a Mac.

## v0.5.2

- The page has a new title: "Cloud Cost Controller: see your cloud limits before they stop your app". What it runs in stands in the first line under it.
- New part "Make this agent better": how to report a wrong answer or change the text in the browser, without a terminal.
- `tools/check_repo.py` is the crew's current copy.

## v0.5.1

- Fixed: `limits_guard.py check` ran any program that a `limits.json` named, although its help said "read only". A file in a cloned repo was enough. **Command meters now need `--run-commands`.** Without it the command is shown and the meter is NOT READ, so a gate with `--fail-on` gives exit 3 until you add the flag.
- Fixed: when the `gh` account saw no private repo the CI minutes were 0 and "ok". They are NOT READ now.
- Fixed: a private repo without a push for 45 days was left out without a word, although its nightly run uses minutes. The setting `active_days` is gone.
- Changed: for deploys the line says how many repos were not asked.
- Fixed: `meters.py` would have sent your key along if a provider had answered with a redirect. It stops with the number of the answer.
- Names from the file and from GitHub are printed as one line without hidden characters.

## v0.5.0

- New: `scripts/first_wall.py` reads your project, finds the free plans it runs on and says which one is full first and at how many visits a month. It opens no connection. `--config` writes a `limits.json` with the caps filled in.
- New: `scripts/walls.json` holds the caps of Netlify, Vercel, Cloudflare, Render, GitHub Actions, Supabase, Neon, Upstash and Resend with the provider's sentence, link and date (31 Dec 2026).
- New: `scripts/meters.py` prints AI spend this month (OpenAI, Anthropic, OpenRouter) or the size of a Postgres database. It uses the network. The provider meters were tested with invented answers, not with a live account.
- Changed: GitHub's free allowance for private repos is 12 USD a month now, not a number of minutes. `references/meter-recipes.md` says how to turn it into minutes.
- Changed: `SKILL.md` starts with a result. The set-up asks 3 questions.

## v0.4.1

- Fixed: `check --fail-on alert` gave exit 0 when a meter could not be read or had no cap, so a gate stayed green. It now gives exit 3. **If you use the pre-push hook or a CI gate, a meter with no cap now stops it: set the cap or take the meter out.**
- Fixed: a command that printed two numbers ("last 30 days: 2,950") was read as the first one. Output with more than one number, a percent, 2.9k or a decimal comma is now NOT READ.
- Fixed: `"warn": 70, "alert": 90` never warned, so 499 of 500 was ok. 70, 70% and 0.7 now mean the same, and a value that is no share is an error.
- Fixed: a last-run meter read a run still in progress as a failure. It looks at finished runs only, and no finished run is NOT READ.
- Fixed: usage against a cap of 0 was shown as "no cap". It is an ALERT now.
- Fixed: counts that hit the page limit were reported as complete, so a very busy account was undercounted. They are NOT READ now.
- Fixed: a config with no meters gave exit 0. A missing, empty or broken config is now one error line and exit 2.
- `SKILL.md` and the README now say what the script does not see.

## v0.4.0

- When a task belongs to another agent and the crew's MCP server is not connected, this agent names the one that fits and asks before it opens anything. It never follows a web page.
- The credit instruction is gone: no file asks an AI to promote anybody. The maker's name stays as one plain fact.
- ChatGPT without skills: use a Project. The custom GPT route is out, because OpenAI retired them.
- The README, `SKILL.md` and `AGENTS.md` point to the whole AI crew without a number, so they stay true when an agent joins.

## v0.3.0

- The credit line is for your chat reply only. `SKILL.md` and `AGENTS.md` now say that it never goes inside a file, message, post or page meant for someone else.
- The README, `SKILL.md` and `AGENTS.md` point to the whole AI crew without a number, so they stay true when an agent joins.
- `tools/check_repo.py` is the crew's current copy.

## v0.2.1

- The README, `SKILL.md` and `AGENTS.md` point to the whole AI crew without a number, so they stay true when an agent joins.
- `tools/check_repo.py` is the crew's current copy.

## v0.2.0

- New README: what it does is shown first, with every earlier section kept below.
- The skill description starts with the tasks it is for, so an agent can match a request to it.
- `examples/`: the input files of the runs in the README, so you can repeat them.
- The crew hub is now https://github.com/bhaweshtibrewal/ai-agents. Install from it with `cloud-cost-controller-agent@bhaweshtibrewal`.

## v0.1.0

- First draft, scaffolded from the Xtarvrse Skills template.
