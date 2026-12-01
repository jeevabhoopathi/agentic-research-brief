# Architecture

Upload `docs/architecture.svg` for the architecture diagram.

The agent is a loop around a live chat model. The model is the only component that decides the plan, the tool arguments, and the sentences in the brief.

1. The CLI takes a natural-language goal.
2. The orchestrator asks the model for a plan and prints that plan before any tool runs.
3. The model then returns one action at a time: a tool call, a revised plan, or a final report.
4. The orchestrator checks that the reply is one JSON object. If it is not, the bad reply goes back to the model with a request to answer in JSON. That check does not choose the research strategy.
5. The tool router runs `web_search`, `wiki_search`, `fetch_page`, or `calculator`. An unknown tool name becomes an error observation so the model can pick again.
6. The optional failure injector can make the first `web_search` time out, or the first `fetch_page` return an unreadable body. It fires once per run. Later calls use the real tool. The model sees the error and chooses the next step.
7. Observations are appended to the conversation. The model continues until it submits a final report or the step budget ends.
8. The run directory stores `transcript.md`, `trace.jsonl`, `report.md`, `report.json`, and `metrics.json`.
9. `eval` compares those metrics with the labels in `evals/cases.json` and writes the monitoring report.

Facts in the brief are supposed to come from tool observations made during that run. The calculator is local arithmetic with a restricted syntax. Search and page fetches happen at call time. There is no bundled dataset.
