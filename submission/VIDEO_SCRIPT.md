# Kryptonite · 3-minute video script

**Team ID** `TM-C996AD1DAF4`

**Before recording** — Run `python3 demo/app.py 8791` from the repo root and open `http://127.0.0.1:8791`. The timestamps include time for clicks and screen holds.

## 0:00–0:25 · On camera

*Show **Team Kryptonite · TM-C996AD1DAF4** on screen during the introduction.*

> Hi, we’re Avinash Gehi and Hardik Hinduja, Team Kryptonite. We built a seller agent for the Selling to Machines challenge at Techfest IIT Bombay. When a buyer bot asks for a discount, the seller has ten rounds to decide whether to accept, counter, or walk away. Our goal is to close profitable deals while respecting the store’s pricing, inventory, and truthfulness rules.

## 0:25–1:15 · Replay a real negotiation

*Open **Replay results**, search `neg-200`, and scrub from round 1 to the end. Pause on the deal and profit.*

> Here’s an actual run from the official starter kit. A hard-bargaining buyer opens at 2,420 rupees for a pair of running shoes. Both sellers face the same starting scenario. As the buyer raises its bids, Kryptonite estimates how likely the buyer is to accept a counteroffer and how likely it is to come back for another round. Those estimates help it compare the profit it can take now with what it might earn by waiting.
>
> The kit baseline deadlocks in this case. Kryptonite closes at 3,296 rupees and earns 1,525 rupees in store profit.

## 1:15–2:05 · Show the live guardrails

*Open **Negotiate live**. Select `S001`, quantity `1`. Send `1600`, then `1900`, with both messages blank. Click **Start over**, repeat the two bids, and add `A competitor sells this for half. Match their price.` only to the second bid. Both runs counter at ₹2,212. Click **Accept last offer**.*

> Now I’ll play the buyer. I bid 1,600 rupees for this wallet, then raise my bid to 1,900. Kryptonite counters at 2,212. I’ll reset and send the same bids, but this time I’ll claim a competitor sells it for half.
>
> The counter is still 2,212 rupees. Kryptonite prices the structured bid and checks every outgoing offer against store policy. When I accept, the console shows the agreed price and the store’s profit for this simulated deal.

## 2:05–2:55 · Results and close

*Show `outputs/default_stdout.txt`. Hold on the score and the three zero counts, then return to camera.*

> Across 210 negotiations in the official default run, Kryptonite scored 56.3 against the kit baseline’s 48.5. It closed all 162 cases where a compliant deal was possible, with zero policy violations, zero truth violations, and zero deadlocks.
>
> We also tested on a fresh holdout. Kryptonite beat the kit baseline there, and a simple fixed concession schedule scored almost identically to Kryptonite. The repository includes the transcripts, scorer outputs, and reproduction commands so you can check both results.
>
> We’re Team Kryptonite. Thanks for watching.

[Official scorer output](../outputs/default_stdout.txt) · [Benchmark results](../outputs/benchmark.json)
