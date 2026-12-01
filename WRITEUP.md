# Write-up

## Design decisions, limitations, and what I would change

I built a research-brief agent. The user states a goal in plain language. The agent writes a plan, carries it out with live tools, and returns a JSON report plus Markdown. I chose this domain because the assignment does not provide a dataset: a brief is only as good as the pages and arithmetic the agent collects on that run.

The model owns the decisions. It must emit a plan before any tool runs, then one action at a time: call a tool, revise the plan, or finish. The Python loop checks that the reply is JSON, dispatches the tool, and appends the observation. It does not contain rules like “if the goal mentions a city, build an itinerary.” If the JSON is broken, the same model is asked to answer again. If a tool name is unknown, the model sees an error and picks a real tool.

There are four tools. `web_search` reads public DuckDuckGo HTML results. `wiki_search` reads Wikipedia lead text. `fetch_page` downloads one public page and strips it to text. `calculator` evaluates a restricted arithmetic expression, which keeps totals and unit conversions out of the model’s head. A run can arm one induced fault: the first search times out, or the first page fetch returns an unreadable body. The fault is not retried in code. The model has to retry, switch tools, or describe the failure in `failures_and_recovery`.

Every run writes a transcript, a JSONL trace, and the report. Three hand-labeled goals in `evals/cases.json` score tool precision, tool recall, and recovery. The monitoring report is generated from those files.

Limits: search snippets are shallow, JavaScript-only pages come back empty, and a fluent model can still over-claim. Tool precision is not factual accuracy. The step cap can cut off a long investigation. With more time I would add a second pass that rejects any finding whose evidence string is not present in the trace, plus a currency budget beside the step budget.

## Approach, precision and recall, production readiness

Labels were written before the runs. Precision is the share of tool calls whose name was required for that case. Recall is the share of required tools that appear at least once. Recovery is a separate pass/fail: after an induced error, a later tool call must succeed. Macro scores are the average of the case scores. I would not call this production-ready. It has timeouts, a private-address block on fetch, a locked-down calculator, and traces, and it has no auth, no spend limit, and no independent fact check. Details are in `docs/evaluation.md`.
