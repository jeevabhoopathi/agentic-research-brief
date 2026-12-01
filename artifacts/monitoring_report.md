# Monitoring report

Figures below come from trace files on disk. They are not typed in by hand.

## Run health

- Runs: 8
- Tool calls: 29
- Tool errors: 2
- Tool error rate: 0.069
- Induced failures: 2
- Runs that recovered after a failure: 2
- Mean latency (seconds): 468.588

## Runs

| Run | Model | Tool calls | Errors | Induced | Recovered | Latency (s) |
| --- | --- | ---: | ---: | ---: | --- | ---: |
| 20261201T084934Z-run | qwen2.5:7b | 3 | 0 | 0 | False | 552.9 |
| 20261201T092749Z-lunch-and-taxi | qwen2.5:7b | 5 | 0 | 0 | False | 439.188 |
| 20261201T093508Z-webb-mirror | qwen2.5:7b | 3 | 0 | 0 | False | 466.906 |
| 20261201T094255Z-python-origin-with-failure | qwen2.5:7b | 2 | 1 | 1 | True | 288.316 |
| 20261201T095725Z-run | qwen2.5:7b | 5 | 0 | 0 | False | 590.694 |
| 20261201T104643Z-lunch-and-taxi | qwen2.5:7b | 5 | 0 | 0 | False | 554.477 |
| 20261201T105558Z-webb-mirror | qwen2.5:7b | 3 | 0 | 0 | False | 464.845 |
| 20261201T110343Z-python-origin-with-failure | qwen2.5:7b | 3 | 1 | 1 | True | 391.376 |

## Tool selection against hand labels

Macro precision 0.778, macro recall 1.0, passed 3 of 3.

| Case | Precision | Recall | Answer check | Missing values | Recovery required | Recovery ok | Passed |
| --- | ---: | ---: | --- | --- | --- | --- | --- |
| lunch-and-taxi | 1.0 | 1.0 | True | None | False | True | True |
| webb-mirror | 1.0 | 1.0 | True | None | False | True | True |
| python-origin-with-failure | 0.333 | 1.0 | True | None | True | True | True |

## How to read precision and recall

A tool call counts as relevant when its name is in that case's `expected_tools` list. Precision is relevant calls divided by all calls in the run. Recall is the fraction of expected tool names that appear at least once. Extra tools lower precision. A missed required tool lowers recall. Recovery is not folded into those two numbers: `recovery_ok` is true when a case that demands recovery has a successful tool call after an earlier failure.

These scores measure tool selection against a label written before the run. They do not measure whether every sentence in the brief is factually correct.
