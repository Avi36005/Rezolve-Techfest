"""Forecast a buyer's willingness to pay from its own bid trajectory.

A time-dependent concession curve (Faratin, Sierra & Jennings, 1998):  w(t) = a + c * t**e,
where w is the bid as a share of list price for the basket, t the buyer turn (0 = opening request),
a the opening level, c >= 0 and e > 0. Fitted by least squares over a grid of e. Nothing here knows
any buyer's private limit, deadline or identity: only the numbers the buyer has already sent.
The forecast is an estimate with an uncertainty, not a fact; callers treat it as such.
"""
import math

E_GRID = [0.4 + 0.05 * i for i in range(153)]


class Forecast:
    def __init__(self, points, noise=0.005, extrap=0.35, move_sd=0.15):
        """points: [(t, w)] observed bid levels. noise: per-point measurement sd from price rounding."""
        self.points = sorted(points)
        self.noise = max(noise, 1e-4)
        self.extrap = extrap
        self.move_sd = move_sd
        self.a, self.c, self.e, self.rms, self.ok = None, 0.0, 1.0, 0.0, False
        self.last_t = self.points[-1][0] if self.points else 0
        self.last_w = self.points[-1][1] if self.points else 0.0
        self.max_w = max((w for _, w in self.points), default=0.0)
        self._fit()

    def _fit(self):
        pts = self.points
        if not pts:
            return
        t0, w0 = pts[0]
        later = [(t - t0, w) for t, w in pts[1:] if t > t0]
        self.a, self.t0 = w0, t0
        if len(later) < 2:
            # one or zero moves seen: linear extrapolation of the single step, with wide uncertainty
            if later:
                dt, w = later[-1]
                self.c, self.e = max(0.0, (w - w0) / dt), 1.0
            return
        best = None
        for e in E_GRID:
            xs = [dt ** e for dt, _ in later]
            den = sum(x * x for x in xs)
            c = max(0.0, sum(x * (w - w0) for x, (_, w) in zip(xs, later)) / den) if den else 0.0
            sse = sum((w0 + c * x - w) ** 2 for x, (_, w) in zip(xs, later))
            if best is None or sse < best[0] - 1e-12:
                best = (sse, c, e)
        sse, self.c, self.e = best
        self.rms = math.sqrt(sse / len(later))
        self.ok = True

    def mean(self, t):
        if self.a is None:
            return 0.0
        dt = max(0.0, t - self.t0)
        w = self.a + self.c * dt ** self.e
        return max(w, self.last_w)

    def sd(self, t):
        ahead = max(0, t - self.last_t)
        base = math.sqrt(self.rms ** 2 + self.noise ** 2)
        if not self.ok:
            base = max(base, 0.03)
        # uncertainty grows with how far ahead we extrapolate and with the size of the predicted move
        move = max(0.0, self.mean(t) - self.last_w)
        return base * (1 + self.extrap * ahead) + self.move_sd * move

    def describe(self):
        return {"a": round(self.a or 0, 4), "c": round(self.c, 5), "e": round(self.e, 2),
                "rms": round(self.rms, 5), "fitted": self.ok}


def norm_cdf(z):
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


def trend_group(points, noise):
    if len(points) < 3:
        return "all"
    first, last = points[0][1], points[-1][1]
    recent = last - points[-2][1]
    average = (last-first) / max(1,points[-1][0]-points[0][0])
    if recent <= max(noise,0.0003):
        return "level"
    if len(points) >= 5 and recent > 0.025 and recent > average * 1.3:
        model = Forecast(points, noise=noise)
        if model.e >= 1.65 and model.rms <= 2.5 * max(noise, .0003):
            return "smooth_growth"
    if len(points) >= 5 and recent > 0.035 and recent > average * 1.3:
        return "fast_acceleration"
    if recent > average * 1.25:
        return "accelerating"
    if recent < average * 0.8:
        return "slowing"
    return "steady"
