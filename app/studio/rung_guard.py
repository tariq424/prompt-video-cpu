"""Per-job rung guard (owner, 2026-11-29: "have exception handlers for each rung which check the logs and retry if possible or
punt to the next rung. these silent failure and spins should be aggressively managed").

Every rung walk (explainer stills, the Director, the Short's shared picture walk) goes through one Guard per job:
  - a failure that reads as passing (429, rate limit, timeout, dropped connection) is retried once after a short pause, only
    when the attempt itself was quick (a slow rung is never run twice);
  - a rung that keeps failing for the same reason is switched OFF for the rest of the job, so the next rungs take over at once:
      * a setup failure (missing file, no source frame, module/key/quota missing): 2 identical failures;
      * any other identical reason, while the rung has not fired once in this job: 4;
      * a rung that has spent SPIN_SECS failing in this job without firing once (spinning wheels);
  - stock, source, illustration and card are never switched off (their failures depend on each beat's content; card is the
    floor and always fires).
The job's log gets one line when a rung goes off, with the reason, and a summary of time spent per rung."""
import re
import threading
import time
from collections import Counter, defaultdict

TRANSIENT = re.compile(r"(\b429\b|\b50[234]\b|rate.?limit|too many requests|timed? ?out|timeout|connection ?(reset|aborted|refused|error)|"
                       r"HTTPSConnection|temporar|ECONNRESET|remote end closed|try again)", re.I)
SYSTEMIC = re.compile(r"(can't read|cannot read|no such file|not found|no module|ModuleNotFound|ImportError|not installed|"
                      r"unauthori[sz]ed|\b401\b|\b403\b|quota|credits|api key|no source frame|not configured|not set up)", re.I)
NEVER_OFF = {"stock", "source", "illustration", "card"}
SPIN_SECS = 600
RETRY_PAUSE = 5.0
RETRY_IF_UNDER = 120.0


def norm(why):
    """A failure reason with the parts that differ per slot (numbers, paths, quotes) removed."""
    s = str(why or "").lower()
    s = re.sub(r"[a-z]:\\[^\s)'\"]*|/[^\s)'\"]+/[^\s)'\"]*", "<path>", s)
    s = re.sub(r"\d+(\.\d+)?", "#", s)
    s = re.sub(r"['\"].*?['\"]", "<q>", s)
    return re.sub(r"\s+", " ", s).strip()[:90]


class Guard:
    def __init__(self):
        self.lock = threading.Lock()
        self.fails = defaultdict(Counter)
        self.fired = Counter()
        self.spent = Counter()          # seconds per rung, all outcomes
        self.fail_secs = Counter()      # seconds per rung spent on failures
        self.off = {}

    def blocked(self, name):
        with self.lock:
            return self.off.get(name)

    def transient(self, why):
        return bool(TRANSIENT.search(str(why or "")))

    def record(self, name, ok, why, secs):
        """-> a log line when this result switches the rung off, else None."""
        with self.lock:
            self.spent[name] += secs
            if ok:
                self.fired[name] += 1
                return None
            self.fail_secs[name] += secs
            if name in NEVER_OFF or name in self.off:
                return None
            key = norm(why); self.fails[name][key] += 1; n = self.fails[name][key]
            reason = None
            if SYSTEMIC.search(str(why or "")) and n >= 2:
                reason = f"{n} identical setup failures: {str(why)[:100]}"
            elif n >= 4 and not self.fired[name]:
                reason = f"{n} identical failures and no success this job: {str(why)[:100]}"
            elif self.fail_secs[name] >= SPIN_SECS and not self.fired[name]:
                reason = f"{self.fail_secs[name] / 60:.0f} min spent failing and no success this job (last: {str(why)[:80]})"
            if not reason:
                return None
            self.off[name] = f"off for this job ({reason})"
            return f"  RUNG OFF: {name} -> {reason}; the next rungs take over for the rest of this job"

    def summary(self):
        with self.lock:
            rows = sorted(self.spent.items(), key=lambda kv: -kv[1])
            return ", ".join(f"{n} {s / 60:.1f} min ({self.fired[n]} fired)" for n, s in rows if s >= 1)


_GUARDS = {}
_GLOCK = threading.Lock()


def for_job(job):
    """One guard per job folder for the life of this server process (a resumed job starts fresh)."""
    key = str(job or "")
    with _GLOCK:
        g = _GUARDS.get(key)
        if g is None:
            g = _GUARDS[key] = Guard()
        return g


def reset(job):
    with _GLOCK:
        _GUARDS.pop(str(job or ""), None)


def run(guard, name, call, outcome, why_of, log, label, stop=lambda: False):
    """Run one rung through the guard. `call()` -> result; `outcome(result)` -> "fired" / "failed" / "skipped";
    `why_of(result)` -> reason. -> (result, off_reason). When the rung is off, call is not made and result is None."""
    if guard is None:
        return call(), None
    off = guard.blocked(name)
    if off:
        return None, off
    t0 = time.time()
    result = call()
    secs = time.time() - t0
    if outcome(result) == "failed" and guard.transient(why_of(result)) and secs < RETRY_IF_UNDER and not stop():
        log(f"{label}{name}: passing failure ({str(why_of(result))[:100]}); retrying once")
        time.sleep(RETRY_PAUSE)
        t1 = time.time(); result = call(); secs += time.time() - t1
    st = outcome(result)
    if st in ("fired", "failed"):
        msg = guard.record(name, st == "fired", why_of(result), secs)
        if msg:
            log(msg)
    return result, None
