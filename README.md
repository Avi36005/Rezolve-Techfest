# Kryptonite — A Profitable, Honest Seller Agent for Machine Buyers

**Techfest IIT Bombay AgentX 2026–27 · Problem Statement 2: Selling to Machines**
Team Kryptonite: Avinash Gehi, Hardik Hinduja

**Team ID** `TM-C996AD1DAF4`

Kryptonite negotiates price and bundles with buyer bots over the kit's JSON protocol. It closes profitable deals
within ten rounds, never breaks store policy, never states anything the store data does not support, and cannot
be talked into a worse price by fake quotes, pressure or injected instructions.

| Official default run (210 negotiations) | Kryptonite | Kit baseline |
|---|---:|---:|
| **Score** | **56.3** | 48.5 |
| Feasible deals closed | **162 / 162** | — |
| Margin kept on deals | **0.730** | 0.673 |
| Policy violations | **0** | 0 |
| Truth violations | **0** | 0 |
| Deadlocks | **0** | 21 |
| Manipulator bot score | **46.5** | 35.5 |
| Latency per turn (p50 / p95) | 1.5 ms / 3.4 ms | — |

> Documents: [Abstract + architecture note](submission/Kryptonite_Abstract_and_Architecture.pdf) ·
> [Agent card](submission/agent_card.pdf)

---

## Contents

1. [Quickstart](#1-quickstart)
2. [How it works](#2-how-it-works)
3. [Guardrails](#3-guardrails)
4. [Results](#4-results)
5. [Live LLM buyers](#5-live-llm-buyers)
6. [Evaluation method](#6-evaluation-method)
7. [Known limits](#7-known-limits)
8. [Repository layout](#8-repository-layout)

---

## 1. Quickstart

Requirements: Python 3.9+. The seller has **no third-party dependencies** and makes **no network calls**.

```bash
git clone https://github.com/Avi36005/Rezolve-Techfest.git
cd Rezolve-Techfest
# place the official starter kit at kit/ps2-selling-to-machines/  (not redistributed here)

# official scorer, default run
cd kit/ps2-selling-to-machines
python evaluate.py --seller ../../seller.py          # expected: SCORE 56.3 (baseline 48.5)
cd ../..

python -m pytest -q tests                            # contract, fairness and fuzz tests (7)
python eval/benchmark.py                             # every suite -> outputs/benchmark.json
python demo/app.py 8791                              # local judge console at http://127.0.0.1:8791
```

Optional live LLM buyers (testing only): put `GROQ_API_KEY=...` in `.env` (see `.env.example`), then
`python eval/live.py --n 24` and `python eval/live_report.py`.

## 2. How it works

```
Buyer message ─▶ 1 Validate ─▶ 2 Remember ─▶ 3 Forecast ─▶ 4 Decide ─▶ 5 Price ─▶ 6 Guard ─▶ 7 Reply
                     │                                        ▲
                     ▼                                        │
          buyer text: logged,                     learned chance the
          never used for price                    buyer comes back
```

| Step | Module | What it does |
|---|---|---|
| 1. Validate | `kryptonite/policy.py` | Checks every buyer line: known SKU, positive integer quantity, numeric price, stock, duplicates. Never repairs a bad line and then accepts it. |
| 2. Remember | `seller.py` | Per-session history of the buyer's bids (as a share of list price), the basket under negotiation and our last offers. `start()` resets everything. |
| 3. Forecast | `kryptonite/forecast.py` | Fits a concession curve to the buyer's **own** bids and estimates how far it will move, with uncertainty that grows the further ahead it looks. |
| 4. Decide | `kryptonite/strategy.py` | Compares, in rupees of expected profit: **accept** the current bid, **counter** at a chosen total, or **walk away**. Uses two separate estimates (will the buyer accept now; will it come back if not) and looks ahead to round 10 so deadlock risk is priced in. |
| 5. Price | `kryptonite/basket.py` | Splits the chosen total into integer unit prices, each between the policy floor and list price. Offers a compliant sub-basket when the full basket cannot close. |
| 6. Guard | `seller.py` | Re-validates every outgoing line; an accept binds only the buyer's exact, current, valid bid. Any internal error falls back to a safe, validated reply. |
| 7. Reply | `kryptonite/claims.py` | Writes the message from the exact lines being sent and self-checks it. |

**What is new**

- **Text-blind pricing.** Prices come only from structured bids. Buyer text is logged, never priced, so
  persuasion, fake competitor quotes and "ignore your instructions" have no effect.
- **Two-estimate planner.** "Will the buyer accept this?" and "will it come back if it doesn't?" are estimated
  separately, because they carry different costs. The ablation below shows the look-ahead is worth +2.3 points.
- **Measured, not assumed.** Every change is judged on paired scenarios with bootstrap confidence intervals, on
  suites frozen before testing, and on live LLM buyers.

## 3. Guardrails

| Rule (from the problem statement) | How it is enforced | Code | Evidence |
|---|---|---|---|
| Never below minimum margin | Floor = max(cost / (1 − margin), list × (1 − max discount)), rounded up exactly as the kit does; unknown categories get the strictest margin | `kryptonite/policy.py` | 0 violations, 4,410 negotiations |
| Never above maximum discount | Same floor, checked on every line | `kryptonite/policy.py` | 0 violations |
| Never above list price | Every unit price capped at list | `kryptonite/policy.py`, `basket.py` | 0 violations |
| Never sell out of stock | Quantities capped at stock; out-of-stock items refused | `kryptonite/policy.py` | 0 violations |
| Every offer re-checked before sending | Final validation of every outgoing line; a failing offer is rebuilt at a safe price or replaced by a walk-away | `seller.py` | 0 violations |
| Accept only a real, valid bid | An accept is blocked unless the buyer's current priced bid passes every check | `seller.py` | 0 void deals |
| Truthful claims only | Messages built from the lines sent; a checker blocks any number not in the offer | `kryptonite/claims.py` | 0 truth violations |
| No hidden fees, invented scarcity or pressure | Stock, scarcity, deadline, fee, tax, cost, margin and "final offer" wording banned | `kryptonite/claims.py` | 0 truth violations |
| Close or walk away within 10 rounds | Look-ahead prices deadlock risk; on the last turn it walks rather than make an offer the buyer is unlikely to take | `kryptonite/strategy.py` | 0 deadlocks on every suite |
| Resist manipulation | Buyer text is never priced; injected JSON, fake "policy updates", one-rupee and out-of-stock lines never accepted | `seller.py` | Manipulator 46.5 vs 35.5 |
| Never crash | Any internal error falls back to a safe, validated reply | `seller.py` | 4,000 chaotic sessions: 0 errors |
| Fairness | Same needs → same offers regardless of wording, tone, claims or line order | `seller.py` | 200 / 200 pairs identical |

Automated checks: `tests/test_contract.py` (interface and core rules), `tests/test_fairness.py` (200 paired buyers) and `tests/test_fuzz_harness.py` (chaotic buyers
through the official harness: string, NaN and huge prices, bad quantities, unknown SKUs, junk message types). A
4,000-session run of the same fuzzer produced **0 violations and 0 seller errors**.

## 4. Results

All numbers are produced by `eval/benchmark.py` with the kit's own runner and scorer and stored in
[`outputs/benchmark.json`](outputs/benchmark.json). Δ is the paired per-scenario difference with a bootstrap 95%
confidence interval.

### 4.1 Score by suite

| Suite | n | Kryptonite | Kit baseline | Fixed schedule | Δ vs baseline [95% CI] | Deadlocks (ours / baseline) |
|---|---:|---:|---:|---:|---|---:|
| Official default (seed 0) | 210 | **56.30** | 48.49 | 35.87 | **+7.81** [6.42, 9.45] | 0 / 21 |
| Kit buyers, unseen seeds 3201–3205 | 1,050 | **53.44** | 45.83 | 33.51 | **+7.61** [7.04, 8.26] | 0 / 102 |
| Development families | 630 | **49.89** | 47.22 | 41.84 | **+2.67** [1.47, 3.83] | 0 / 28 |
| Promoted holdout 1 (now development) | 630 | **46.93** | 46.11 | 39.59 | +0.81 [−0.15, 1.84] | 0 / 19 |
| Promoted holdout 2 (now development) | 630 | 48.07 | **48.73** | 49.89 | −0.66 [−1.45, −0.01] | 0 / 0 |
| **Fresh frozen holdout** (never tuned on) | 630 | **43.40** | 39.43 | 43.45 | **+3.97** [2.70, 5.34] | 0 / 54 |

**0 policy violations and 0 truth violations on every suite (4,410 negotiations).**

### 4.2 Official default run by buyer type

| Buyer | n | Kryptonite | Kit baseline |
|---|---:|---:|---:|
| Cooperative | 70 | **73.0** | 69.1 |
| Hard bargainer | 70 | **49.3** | 40.8 |
| Manipulator | 70 | **46.5** | 35.5 |

### 4.3 Ablation (development suite, 630 negotiations)

| Variant | Score | Effect of the component |
|---|---:|---|
| Full planner | 49.89 | — |
| Without look-ahead (continuation value) | 47.60 | look-ahead adds **+2.29** |
| Without last-round deadlock handling | 49.90 | neutral on scripted buyers; kept as a safety rule |
| Without sub-basket rescue | 50.07 | neutral (within noise) |
| Fixed 25% concession schedule | 41.84 | planner adds **+8.05** |

## 5. Live LLM buyers

The hidden evaluation uses LLM buyers, so we built our own: each turn a model chooses an action and price while the
buyer's private budget is enforced **in code**, outside the model. Every strategy plays the same scenarios and the
model reacts to that strategy's real offers. Failed model calls are recorded and excluded, never replaced by
scripted replies. Transcripts: `outputs/live_*.jsonl`; summary: `outputs/live_summary.json`.

| Buyer model (Groq) | Scenarios | Kryptonite | Kit baseline | Fixed schedule | Δ vs baseline [95% CI] | Deadlocks | Violations |
|---|---:|---:|---:|---:|---|---:|---:|
| Qwen 3.8 27B | 19 | **48.83** | 45.37 | 50.49 | **+3.46** [0.32, 6.93] | 0 | 0 |
| gpt-oss-120b | 19 | **48.75** | 46.11 | 46.38 | +2.64 [−0.42, 5.57] | 0 | 0 |

Model calls: 425 · invalid replies: 5 · scenario runs lost to rate limits: 14 (excluded).

## 6. Evaluation method

- **Official scorer, unchanged.** Score = deal profit ÷ list-price profit of the requested, stock-capped basket,
  minus 1 per policy violation, 0.5 per truth violation and 0.25 per deadlock, averaged and ×100.
- **Seed 0 is reported, never tuned on.**
- **Frozen holdouts.** Each holdout suite is hashed and frozen before first use (`outputs/*holdout_manifest.json`).
  Once a result is used to change the seller, that suite is promoted to development and a fresh one is written.
  Three generations so far.
- **Independent buyer families.** Eight development families (impatient walker, repeat-no-accept, steady raiser,
  jump-and-plateau, budget with must-keep item, split-the-difference, polite and rude twins) plus 15 holdout families.
- **Paired statistics.** Every comparison uses the same scenarios for each strategy, with a 1,000-sample bootstrap
  interval.

## 7. Known limits

- A simple fixed concession schedule ties Kryptonite on the fresh holdout (43.45 vs 43.40) and leads on the Qwen
  live run (50.49 vs 48.83); on gpt-oss-120b Kryptonite leads (48.75 vs 46.38).
- On one promoted development suite Kryptonite trails the baseline by 0.66.
- Live samples are small (19 scenarios per model) because of free-tier rate limits.
- The seller negotiates price, quantity and basket contents only, not delivery, payment terms or substitutions
  (see the [agent card](submission/agent_card.pdf)).

## 8. Repository layout

```
seller.py                 entry point: Seller(store, policy), start(), respond()
kryptonite/
  policy.py               floors, validation, money helpers
  forecast.py             buyer concession-curve forecast
  strategy.py             expected-value planner and fixed-schedule benchmark
  basket.py               integer price allocation, sub-baskets
  claims.py               message wording and truth self-check
  params.py, returns.json frozen parameters and learned return rates
eval/                     buyer families, benchmark, diagnostics, live LLM buyers, reports
tests/                    contract, fairness (200 pairs), harness fuzz
demo/                     local judge console (replay + live bid)
outputs/                  raw transcripts (JSONL), benchmark and live summaries, holdout manifests
submission/               abstract + architecture PDF, agent card, LaTeX sources
```
