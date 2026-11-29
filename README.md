# Kryptonite · PS2 Selling to Machines (Techfest AgentX 2026–27)

A seller agent that negotiates price and bundles with buyer bots, stays inside store policy, and makes no claim
the store data does not support. Pricing is deterministic and never reads buyer text, so fake competitor quotes
and hidden instructions cannot move a price.

## Quickstart

```bash
# 1. Put the official starter kit at kit/ps2-selling-to-machines/ (not redistributed here)
# 2. Python 3.9+, no extra dependencies for the seller
cd kit/ps2-selling-to-machines && python evaluate.py --seller ../../seller.py   # official scorer, seed 0
cd ../.. && python -m pytest -q tests                                           # contract tests
python eval/benchmark.py                                                        # all suites -> outputs/benchmark.json
```

## How it decides

- **Expected-value planner** (`kryptonite/strategy.py`): each round compares accepting the current legal bid,
  offering a basket at total T (P(accept | T) × profit + P(buyer returns) × value of continuing), and walking away (0),
  by backward induction to round 10, with a deadlock penalty on the last round.
- **Buyer forecast** (`kryptonite/forecast.py`): fits the buyer's own concession curve w(t) = a + c·t^e to its bids.
- **Guardrails**: every outgoing line is validated against floor price (min margin / max discount), list price and
  stock; accept only binds an exact, valid priced basket; text claims are self-checked against store data.
- **Concession control**: at most 70% of the remaining gap per round; asks are raised only in rounds 9–10.

## Measured results (`outputs/benchmark.json`, official kit evaluator, n per suite shown)

| Suite | n | Kryptonite | Kit baseline | Δ vs baseline [95% CI] |
|---|---|---|---|---|
| Official default, seed 0 | 210 | **56.30** | 48.49 | +7.81 [6.42, 9.45] |
| Kit buyers, unseen seeds | 1050 | **53.44** | 45.83 | +7.61 [7.04, 8.26] |
| Fresh frozen buyer families (one look) | 630 | **43.40** | 39.43 | +3.97 |
| Manipulator bot (default run) | 70 | **46.5** | 35.5 | 0 deadlocks vs 15 |
| Live LLM buyer: Qwen 27B (Groq) | 19 | **48.83** | 45.37 | +3.46 [0.32, 6.93] |
| Live LLM buyer: gpt-oss-120b (Groq) | 19 | **48.75** | 46.11 | +2.64 [-0.42, 5.57] |
| Development families | 630 | 49.89 | 47.22 | +2.67 [1.47, 3.83] |

Default run: 162/162 feasible deals closed (all full baskets), 0 policy violations, 0 truth violations, 0 deadlocks,
p50 0.8 ms per turn. Zero policy violations, truth violations and deadlocks on every suite (4,200+ negotiations).

## Known limits (measured, not hidden)

- A plain fixed-price schedule ties us on the fresh holdout (43.45 vs 43.40) and leads on the Qwen live run (50.49).
- On one promoted development suite we trail the baseline (48.07 vs 48.73).
- Live LLM samples are small (19 scenarios per model, free-tier rate limits); 14 gpt-oss scenario runs failed on rate limits and are excluded, never substituted.

## Layout

`seller.py` entry · `kryptonite/` policy, strategy, forecast, basket, claims · `eval/` buyers, benchmark, diagnostics ·
`tests/` · `demo/` local replay page · `outputs/` raw JSONL transcripts and summaries.
