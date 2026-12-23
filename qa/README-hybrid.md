# HassIL-first / GigaEdge fallback – isolated proof of concept

## Verified result

[Run 51350547993](https://github.com/andreia5500/gigaedge-ha/actions/runs/51350547993) tested 160 identical requests per mode, split into four isolated containers with network disabled and the same 40-device virtual house. All 320 request-level results are available in the job logs.

| Metric | GigaEdge only | Hybrid |
|---|---:|---:|
| Exact expected results | 155/160 | 160/160 |
| Unintended state changes | 5 | 0 |
| Mean response time | 0.925 s | 0.596 s |
| p95 | 2.624 s | 2.858 s |
| Simple light command correctness | 107/112 | 112/112 |
| Simple light command mean | 0.738 s | 0.225 s |

74/160 hybrid requests matched HassIL (mean 6.25 ms, p95 11.5 ms); 86 fell back to the model (mean 1.10 s). These timings are measured on the CI runner and are not an N100 hardware benchmark.

## Scope and next integration

The hybrid router uses strict Russian HassIL sentence templates for named virtual lights and temperature sensors. Unmatched text is passed intact to the original GigaEdge model. It is not a full native Home Assistant conversation agent and is not deployed to the live house. The benchmark does not establish safety for arbitrary commands: prior 600 advanced queries demonstrated erroneous extra actions. Real switches, security, water and heaters must not be exposed until authorization, exact entity matching, conservative ambiguity handling, and isolated tests against actual integration are implemented.

Home Assistant Assist can prioritize its native local intent recognition before a custom conversation agent. In a future integration, use a dedicated agent and narrow read-only entity allowlist first, require disambiguation before actions, and do not pass an administrative HA token or enable arbitrary service calls.

Run the workflow manually to reproduce; read the paired HYBRID JSON rows rather than treating workflow completion as model correctness.
