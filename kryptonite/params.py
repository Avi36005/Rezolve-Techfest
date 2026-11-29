"""Frozen planner parameters. Regenerate the hazard table with `python run.py calibrate` (development
seeds and development buyer families only); the release manifest records this file's hash.
"""

# P(buyer leaves | our offer at round t was not accepted), by opener class.
# "near": the opening bid was already within 10% of our floor for the basket (little room left to concede).
# "far": it opened further below. Index 0 is unused; index t is round t. Values are shrunk estimates.
HAZARD = {
    "near": [0.0, 0.0, 0.0, 0.183, 0.001, 0.001, 0.902, 0.006, 0.28, 0.566, 0.019],
    "far":  [0.0, 0.0, 0.0, 0.006, 0.0, 0.0, 0.013, 0.078, 0.076, 0.169, 0.0],
}
NEAR_OPEN = 0.90          # opening bid >= NEAR_OPEN x floor share -> "near"
EV_TOLERANCE = 0.0003      # share of potential profit we give up to choose the buyer-friendlier price
WALK_EPS = 0.002          # walk when the best expected value is below this share of potential
WALK_WINDOW = 0           # ...and only in the last WALK_WINDOW + 1 rounds (an early walk never adds value)
EXTRAP = 0.15             # forecast uncertainty growth per round ahead
MOVE_SD = 0.05              # extra forecast sd per unit of predicted concession
ANCHOR_ROUNDS = 2         # rounds before the curve can be fitted: hold near list
ANCHOR_STEP = 0.15        # round-2 ask moves this share of the way from list toward the floor
MONOTONE_ASKS = False     # if True, never raise an ask on the same basket; else see RAISE_FROM
DEADLOCK_PENALTY = 0.25   # scorer's deadlock penalty, as a share of potential value
HAZARD_FLOOR = 0.0         # minimum P(buyer leaves) assumed in rounds 2..R-1 (deadlines are unknown)
ACCEPT_SHARE = 1.0         # take a legal bid worth at least this share of the best offer's expected value
RAISE_FROM = 9             # with MONOTONE_ASKS off, the planner may raise its own ask only from this round
FINAL_MOVE_SD = 0.0        # extra last-round sd per unit of predicted concession (a miss there is a deadlock)
MAX_STEP = 0.7             # largest share of the (last ask - floor) gap conceded in one round
HOLD_BETA = 0              # Boulware ask floor: T >= F + (L-F)*HOLD_TOP*(1-(k/R)^HOLD_BETA); 0 = off
HOLD_TOP = 1.0
HAZARD_SCALE = 1.0         # multiplier on learned mid-negotiation leave probabilities
HOLD_P = 0.0               # if the buyer-friendliest equally good ask has P(accept) below this, hold the highest
HOLD_SHARE = 1.0           # hold no higher than this share of the forecast final willingness to pay
HOLD_AHEAD = 10            # hold target looks this many rounds ahead
HOLD_MIN_E = 1.5           # only hold for slow-then-fast (Boulware) concession curves
HOLD_MIN_PTS = 3
FINAL_MIN_P = 0.5          # on the last turn, offer only if P(accept) >= this; else walk
