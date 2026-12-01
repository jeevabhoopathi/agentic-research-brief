# Evaluation

## Labels

`evals/cases.json` was written by hand, before any scored run. Each case has:

- a goal
- `expected_tools`: the tool names that case actually needs
- `expect_recovery`: whether the run must succeed at a tool call after an earlier failure
- `inject_failure`: which single induced fault to arm, if any
- a short note about why that label was chosen

The agent does not write these labels. `artifacts/labeled_traces.json` joins each label to the trace from that run.

## Precision and recall

For one run:

- A tool call is relevant when its name is in `expected_tools`.
- Precision = relevant calls / all tool calls.
- Recall = (expected tool names that appear at least once) / (all expected tool names).

Macro precision and macro recall are the unweighted means across cases.

Extra tools lower precision. That is deliberate. The Python-origin case expects `web_search` and also arms a timeout. If the model recovers by calling `wiki_search`, recall stays 1 and precision falls. The recovery flag records the adaptation separately, so a sensible extra tool is not hidden inside the precision number.

## What the scores do not mean

Precision and recall here are about tool selection. They do not grade whether every sentence is true. Factual mistakes can remain inside a high tool-selection score. The report schema forces uncertainties and sources so a reader can check the claims against the trace.

## Production readiness

This is a local research prototype.

In place today:

- secrets only through environment variables
- per-request timeouts
- fetch limited to public http(s) URLs, with private and loopback addresses blocked
- calculator rejects imports, attributes, and huge exponents
- a hard step budget
- structured traces and a monitoring report

Not in place:

- authentication, multi-user tenancy, or a review queue
- a cost cap in currency, only a step cap
- a second model that checks claims against sources
- browser rendering for pages that need JavaScript
- retries inside a tool. Recovery is left to the model so the transcript shows the decision

I would not put this on an open network endpoint without an allowlist for fetch hosts, an authentication layer, and a spend limit on the model API.
