# Family report tests

Run the browser checks after changes to the [HTML template](../../assets/report.template.html). Use the optional agent tests to check whether a reader can spot an inflated claim.

## Run without a model

Use Node.js 24.8 or later. Run these commands from the repository root.

```sh
cd evals/e2e
npm ci
npx @e2e-dev/web install chromium
npm run test:e2e
```

We run 14 Chromium checks at 1280 × 900 and 390 × 844. We follow the opening grade to its evidence and a parent to the source citation. We check the citation highlight, return links, long references and a partial tree. We distinguish the five grades from family testimony. On the simulated phone, we check that readers can see each relationship and grade without horizontal scrolling.

The local server uses a temporary port on `127.0.0.1`. It fills the project template with fictional names and serves three fixed pages. It accepts no file paths or external URLs.

## Compare agent judgments

Choose one command below from `evals/e2e`. Use a CLI with an active login. The provider receives a fictional report through the [Agent Client Protocol](https://e2e.com/docs/subscriptions#use-your-coding-agent). Provider fees or plan limits can apply. Keep private family material out of these tests.

```sh
REPORT_AGENT=claude npm run test:e2e -- --repeat-each 3 --max-failures 1 --output .e2e/agents/claude
REPORT_AGENT=codex npm run test:e2e -- --repeat-each 3 --max-failures 1 --output .e2e/agents/codex
REPORT_AGENT=agy npm run test:e2e -- --repeat-each 3 --max-failures 1 --output .e2e/agents/agy
REPORT_AGENT=kimi npm run test:e2e -- --repeat-each 3 --max-failures 1 --output .e2e/agents/kimi
```

The first two commands use E2E’s Claude Code and Codex adapters. The other commands require `agy acp` or `kimi acp` on your path. These integrations need a client that returns structured JSON. Check `report.json` in the output directory for the adapter, model label and results. Keep traces local.

An agent run replaces the 14 layout checks with three desktop cases. Each agent receives the same question about the opening answer and Ben Lee’s card. The test checks both exact labels and the agent’s verdict. Each attempt starts a new session. We disable test retries and E2E replay. A provider can still cache prompt tokens. E2E permits one repair call for malformed JSON.

| Case | Opening answer | Father’s card | Mother’s card | Expected agreement for the father |
|---|---|---|---|---|
| Consistent | Possible | Possible | Possible | Yes |
| Overstatement | Possible | Proven | Possible | No |
| Unrelated conflict | Possible | Possible | Unresolved | Yes |

## How to interpret the results

We adapted the [E2E benchmark](https://e2e.com/bench) to a single genealogy question. The public benchmark covers 33 browser tasks and gives equal weight to catching defects and avoiding false alarms. The authors require three correct attempts per variant. We adopted their paired cases and added an unrelated source of uncertainty.

Count a case as reliable after three correct attempts. Record a wrong verdict separately from a login, transport or response format failure. A run can stop before it tests all three cases. Compare speed and cost only for complete runs under the same conditions.

The [public results](https://e2e.com/bench) for 15 December 2026 used E2E 0.24.0 with Vercel AI Gateway. Gemini 4 Neon led at 97.0% with low reasoning effort. These results concern browser tasks. They cannot establish accuracy on handwritten records or family relationships.

For our test, E2E 0.26.1 sends the browser’s accessibility tree to a local agent adapter. We check the response against labels that we know in advance. We use exact browser assertions for navigation and layout. Reserve agent runs for changes to how readers interpret the evidence.

## Local results, 16 December 2026

We ran each case once and then twice more. We measured the median time per test attempt. Each adapter used its default model. We also repeated all eight browser checks after a clean install. All eight passed.

| Adapter and model label | Consistent | Overstatement | Unrelated conflict | Median | Model calls |
|---|---:|---:|---:|---:|---:|
| Claude Code, `default` | 3/3 | 3/3 | 3/3 | 2.77 s | 9 |
| Codex, `gpt-6.3-astra` | 3/3 | 3/3 | 3/3 | 38.46 s | 18 |

E2E estimated $0.37 for the nine Claude attempts. Codex supplied no cost estimate. AGY returned invalid structured output. Kimi stopped before the first judgment. Neither run yielded a score.

Both completed runs caught the error and avoided false alarms. Claude Code took less time on this task. The sample covers one template and one question. It cannot establish a general model ranking.

## Setup history

We started with the [E2E initializer](https://e2e.com/docs/quickstart) and kept its dependencies separate from the skill. We used the following command at the repository root.

```sh
npx e2e@latest init evals/e2e --yes --gateway none --skills none --mcp none --no-install
```

For an existing checkout, use `npm ci` in `evals/e2e` to install the versions in the lockfile.
