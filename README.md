# Agentic research brief

A small autonomous agent. It takes a natural-language goal, writes a plan before it acts, calls live tools, adapts when a tool fails, and saves a structured brief.

The model decides the plan, the tool arguments, and the wording. The Python code checks JSON, runs the tool, and records the trace. It does not ship canned answers for goals.

## What you need

- Python 3.11 or newer (tested on 3.14)
- An OpenAI-compatible chat API key

No third-party packages are required.

## Setup

From this directory:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e .
copy .env.example .env
```

Edit `.env`:

```text
OPENAI_API_KEY=your-key
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_MODEL=gpt-4o-mini
```
### Option B: Run locally with Ollama (no API key required)

If you prefer a local model, install [Ollama](https://ollama.com/) and download a model:

```powershell
ollama pull qwen2.5:7b
```
Then use these settings in your `.env` file instead of the OpenAI settings above:

```text
OPENAI_API_KEY=ollama
OPENAI_BASE_URL=http://localhost:11434/v1
OPENAI_MODEL=qwen2.5:7b
```
Make sure Ollama is running before starting the agent. The first run may take longer while the model loads.

The same variables work with Groq, OpenRouter, or a local Ollama server. Examples are in `.env.example`. Existing environment variables override `.env`.

## Run one goal

```powershell
python -m agentic_brief run "A team of 4 shares a 86 dollar dinner and a 12.5 dollar tip. What does each person pay? Use the calculator."
```

Force the first web search to time out, so the transcript shows recovery:

```powershell
python -m agentic_brief run --inject-failure web_search_timeout "Find a short public description of the Python programming language and the year it was first released. If search fails, recover with another public source."
```

Or pass a file with a single goal:

```powershell
python -m agentic_brief run --goal-file examples\lisbon.txt
```

Each run creates a folder under `runs/` with:

- `transcript.md` — plan, tool calls, observations, final brief
- `trace.jsonl` — the same events as JSON
- `report.md` and `report.json` — the structured result
- `metrics.json` — tool counts, errors, recovery, latency

The plan is printed before the first tool call.

## Run the labeled evaluation

Three goals are in `evals/cases.json`. Labels were written before the run. The third case times out the first search on purpose.

```powershell
python -m agentic_brief eval --copy-samples
```

That command writes:

- `artifacts/monitoring_report.md`
- `artifacts/monitoring_report.html`
- `artifacts/monitoring_report.json`
- `artifacts/labeled_traces.json`
- `artifacts/eval_scores.json`
- `samples/<case-id>/` copies of each transcript, when `--copy-samples` is set

Rebuild the dashboard from whatever is already in `runs/`:

```powershell
python -m agentic_brief monitor
```
## Monitoring dashboard

The monitoring dashboard summarizes agent runs, tool usage, errors,
recovery behavior, latency, and evaluation results.

![Monitoring dashboard overview](docs/monitoring-demo1.png.jpeg)

![Monitoring dashboard evaluation results](docs/monitoring-demo2.png.jpeg)

## Tests

Offline tests cover the calculator, URL safety, JSON parsing, the plan-before-tools order, and recovery bookkeeping. They do not call a model API.

```powershell
python -m unittest discover -s tests -v
```

## Tools

| Tool | What it does |
| --- | --- |
| `web_search` | Public DuckDuckGo HTML results for a query |
| `wiki_search` | Wikipedia search plus the lead extract |
| `fetch_page` | Plain text of one public http(s) page |
| `calculator` | Arithmetic only: `+ - * / % **`, parentheses, `sqrt`, `abs`, `round`, `min`, `max` |

`fetch_page` refuses `localhost`, loopback, and private addresses. The calculator rejects imports and attribute access.

`--inject-failure web_search_timeout` fails the first search once, then real calls proceed. `--inject-failure fetch_bad_response` does the same for the first page fetch. Recovery is the model's next action, not an automatic retry hidden in the tool.

## Submission map

| Deliverable | Path |
| --- | --- |
| Source and setup | this README |
| Architecture diagram | `docs/architecture.svg` |
| Sample transcripts | `samples/` after `eval --copy-samples` |
| Write-up | `WRITEUP.md` |
| Labeled traces | `evals/cases.json`, `artifacts/labeled_traces.json` |
| Monitoring report | `artifacts/monitoring_report.html` |
| Short answers for the form | `docs/SUBMISSION_ANSWERS.md` |

## Layout

```text
src/agentic_brief/   agent loop, tools, trace, eval, CLI
evals/cases.json     hand-labeled goals
tests/               offline checks
docs/                diagram, evaluation notes, form answers
examples/goals.txt   extra goals
```

## Limits

Search snippets are short. Pages that need JavaScript will look empty. The scores in the monitoring report measure tool choice and recovery, not a full fact check of the prose. Step count defaults to 8 tool calls.
