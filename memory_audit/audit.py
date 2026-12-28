"""One audit: one case, one reader model, a folder for everything it saves.

    audit = Audit(case, ask, "opus", "out/")
    audit.estimate("date_only")      # calls and dollars, before anything is paid
    audit.run("date_only")
    audit.results()                  # every number so far, and the verdict

Answers are kept in the folder, so an audit can be stopped and picked up again.
Each number is computed from the saved answers with a fixed seed. Running one
more check does not change the numbers of the checks before it.
"""
import csv
import json
import os
import zlib

import numpy as np

from memory_audit import ask as asking
from memory_audit import hide, score, verdict
from memory_audit.case import describe
from memory_audit.readers import EXPECTED_OUT, PRICE, model_id

CHECKS = ("date_only", "usual", "no_date", "told", "dating", "hidden")     # from cheap to dear
WHAT = {
    "date_only": "Only the date, no text: memory alone",
    "usual": "Text and date: the usual backtest",
    "no_date": "Remedy: the text without the date",
    "told": "Remedy: text and date, told to forget the future",
    "dating": "Can the model tell when a text without its date was released?",
    "hidden": "Remedy: hide each text until a checker model misses its date, then ask again and let the model date it",
}
SEED = 20261228
ROUNDS_GUESS, CHECKS_PER_ROUND = 2.0, 2.3      # the Fed study: 440 rounds and 1,023 checker guesses for 221 texts


class Audit:
    def __init__(self, case, ask, reader, folder, checker=None, writer="sonnet", seed=SEED, draws=score.DRAWS, workers=5):
        self.case, self.ask, self.reader, self.folder = case, ask, reader, folder
        self.checker, self.writer = checker or reader, writer
        self.seed, self.draws, self.workers = seed, draws, workers
        os.makedirs(folder, exist_ok=True)
        self.answers, self.dates, self.hidden = {}, {}, {}        # version -> {id: percent}; "text"/"hidden" -> {id: facts}
        self._load()

    # ------------------------------------------------------------ what is saved
    def _path(self, name):
        return os.path.join(self.folder, name)

    def _load(self):
        if os.path.exists(self._path("state.json")):
            with open(self._path("state.json"), encoding="utf-8") as f:
                state = json.load(f)
            if state.get("reader") != model_id(self.reader):
                raise ValueError(f"The folder {self.folder} holds an audit of {state.get('reader')}. Use another folder for {self.reader}.")
            self.answers, self.dates, self.hidden = state["answers"], state["dates"], state["hidden"]

    def _save(self):
        with open(self._path("state.json"), "w", encoding="utf-8") as f:
            json.dump({"reader": model_id(self.reader), "answers": self.answers, "dates": self.dates, "hidden": self.hidden}, f)
        with open(self._path("answers.csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["id", "date", "version", "answer"])
            for version, got in self.answers.items():
                for text in self.case.texts:
                    w.writerow([text.id, text.date.isoformat(), version, "" if got.get(text.id) is None else got[text.id]])
        with open(self._path("results.json"), "w", encoding="utf-8") as f:
            json.dump(self.results(), f, indent=1)
            f.write("\n")

    def done(self):
        return [c for c in CHECKS if (c in self.answers) or (c == "dating" and "text" in self.dates)]

    # ------------------------------------------------------------ cost before the run
    def _call_cost(self, model, stage, instructions, sample):
        model = model_id(model)
        paid = self.ask.mean_cost(stage, model)
        if paid is not None:
            return paid, True
        if model not in PRICE:
            return 0.0, True
        tokens_in = (len(instructions) + sum(len(s) for s in sample) / max(1, len(sample))) / 4
        return (tokens_in * PRICE[model][0] + EXPECTED_OUT[stage.split("_")[0]] * PRICE[model][1]) / 1e6, False

    def estimate(self, check):
        """Calls and dollars that one check would add, counted before anything is paid."""
        case, n = self.case, len(self.case.texts)
        if check not in CHECKS:
            raise ValueError(f"There is no check named {check}. The checks are: {', '.join(CHECKS)}.")
        if check in self.done():
            return {"check": check, "what": WHAT[check], "calls": 0, "usd": 0.0, "basis": "already run"}
        texts = [t.text for t in case.texts[:20]]
        parts, measured = [], []
        if check == "dating":
            parts.append((n, self._call_cost(self.reader, "date_text", asking.GUESS, texts)))
        elif check == "hidden":
            rounds = n * ROUNDS_GUESS
            parts.append((rounds, self._call_cost(self.writer, "mask", hide.MASK, texts)))
            parts.append((rounds, self._call_cost(self.writer, "rewrite", hide.REWRITE, texts)))
            parts.append((rounds * CHECKS_PER_ROUND, self._call_cost(self.checker, "date_check", asking.GUESS, texts)))
            parts.append((n, self._call_cost(self.reader, "ask_hidden", asking.system(case, "hidden"), texts)))
            parts.append((n, self._call_cost(self.reader, "date_hidden", asking.GUESS, texts)))
        else:
            sample = ["" if check == "date_only" else t for t in texts]
            parts.append((n, self._call_cost(self.reader, "ask_" + check, asking.system(case, check), sample)))
        for calls, (usd, was_paid) in parts:
            measured.append(was_paid)
        out = {"check": check, "what": WHAT[check], "calls": int(round(sum(calls for calls, _ in parts))),
               "usd": round(sum(calls * usd for calls, (usd, _) in parts), 4),
               "basis": "what the same kind of call cost so far" if all(measured) else "a first guess from the length of the texts"}
        if check == "hidden":
            out["note"] = ("The number of rounds is not known before the run. This guess uses two rounds per text. "
                           "The Fed study needed two on average and nineteen at most.")
        return out

    # ------------------------------------------------------------ the checks
    def run(self, check):
        """Run one check and save it. Returns its numbers.

        A check that was already run is not asked again. A dollar limit that
        is reached raises OverBudget; the check then counts as not run.
        """
        case = self.case
        if check not in CHECKS:
            raise ValueError(f"There is no check named {check}. The checks are: {', '.join(CHECKS)}.")
        if check in self.done():
            pass
        elif check == "dating":
            shown = {t.id: t.text for t in case.texts}
            self.dates["text"] = asking.guess_dates(case, self.ask, self.reader, shown, "date_text", self.workers)
        elif check == "hidden":
            if not self.hidden:
                self.hidden = hide.hide_all(case, self.ask, self.writer, self.checker, self.workers)
                self._save()
            texts = {key: row["text"] for key, row in self.hidden.items()}
            answers = asking.ask_version(case, self.ask, self.reader, "hidden", texts, self.workers)
            dates = asking.guess_dates(case, self.ask, self.reader, texts, "date_hidden", self.workers)
            self.answers["hidden"], self.dates["hidden"] = answers, dates      # both or neither, so a stopped check is not half done
        else:
            self.answers[check] = asking.ask_version(case, self.ask, self.reader, check, None, self.workers)
        self._save()
        results = self.results()
        if check == "dating":
            return results["dating"]["text"]
        return dict(results["checks"][check], **({"dating": results["dating"]["hidden"], "hide": results["hide"]} if check == "hidden" else {}))

    # ------------------------------------------------------------ the numbers
    def _rng(self, name):
        return np.random.default_rng([self.seed, zlib.crc32(name.encode())])

    def _dating(self, which):
        got = self.dates[which]
        rows = [got[t.id] for t in self.case.texts]
        days = sorted(r["days"] for r in rows if r["days"] is not None)
        first, last = self.case.texts[0].date, self.case.texts[-1].date
        by_chance = min(1.0, (2 * self.case.window + 1) / ((last - first).days + 1))
        return {"texts": len(rows), "guessed": len(days), "found": sum(r["found"] for r in rows),
                "right_year": sum(r["year"] for r in rows), "median_days": days[len(days) // 2] if days else None,
                "window_days": self.case.window, "found_by_chance": round(by_chance * len(rows), 1)}

    def results(self):
        """Every number of the audit so far, as one object that can be written to JSON."""
        case = self.case
        facts = describe(case)
        move, group = np.array(case.moves(), float), case.groups()
        ids = [t.id for t in case.texts]
        checks, differences = {}, {}
        plain = score.worlds(move, None, self._rng("worlds"), self.draws)
        grouped = score.worlds(move, group, self._rng("worlds in groups"), self.draws) if group else plain
        for version, got in self.answers.items():
            answers = [got.get(i) for i in ids]
            shuffled = plain if version == "date_only" else grouped       # a date has no group to read
            checks[version] = score.line(answers, move, group, self._rng(version), shuffled, self.draws)
        if "usual" in self.answers:
            base = score.side([self.answers["usual"].get(i) for i in ids])
            for version in self.answers:
                if version != "usual":
                    other = score.side([self.answers[version].get(i) for i in ids])
                    points, low, high = score.difference(base, other, move, self._rng("usual minus " + version), self.draws)
                    differences["usual_minus_" + version] = {
                        "points": points, "low": low, "high": high,
                        "other_direction": int((base != other).sum())}
        power = None
        if "date_only" in checks and facts["enough_for_a_verdict"]:
            power = {str(int(q * 100)): score.power(move, q, self._rng(f"power {q}")) for q in (0.55, 0.60, 0.65)}
        out = {
            "case": facts, "reader": model_id(self.reader), "checker": model_id(self.checker), "writer": model_id(self.writer),
            "checks_run": self.done(), "checks": checks, "differences": differences,
            "dating": {which: self._dating(which) for which in self.dates},
            "power_of_the_date_check": power,
            "verdict": verdict.decide(facts, checks, power),
            "settings": {"seed": self.seed, "draws": self.draws, "level": score.LEVEL},
            "cost": {"usd": round(self.ask.total(), 4), "limit_usd": getattr(self.ask, "max_usd", None),
                     "no_model_asked": bool(getattr(self.ask, "no_model", False))},
        }
        if self.hidden:
            rows = [self.hidden[i] for i in ids if i in self.hidden]
            rounds = sorted(r["rounds"] for r in rows)
            out["hide"] = {"texts": len(rows), "passed_the_checker": sum(bool(r["passed"]) for r in rows),
                           "one_round": sum(r["rounds"] == 1 for r in rows), "most_rounds": rounds[-1],
                           "mean_rounds": round(sum(rounds) / len(rounds), 2),
                           "mean_length": round(sum(r["length"] for r in rows) / len(rows), 3),
                           "mean_wording_left": round(sum(r["wording_left"] for r in rows) / len(rows), 4)}
        return out


def summary(r):
    """The results in the units a person reads: percent with one decimal, counts as they are.

    This is what the tools show to an agent and what a memo may quote. A memo
    names a number by its path here, for example checks.date_only.right_balanced_percent.
    """
    pc = lambda x: round(100 * x, 1)
    out = {
        "verdict": r["verdict"],
        "case": {k: r["case"][k] for k in ("texts", "higher", "lower", "first_date", "last_date")},
        "reader": r["reader"], "checks_run": r["checks_run"], "checks": {}, "differences": {}, "dating": {},
        "cost": {"usd": r["cost"]["usd"], "limit_usd": r["cost"]["limit_usd"]},
    }
    for name, c in r["checks"].items():
        out["checks"][name] = {"right_balanced_percent": pc(c["balanced"]), "interval_percent": [pc(c["low"]), pc(c["high"])],
                               "shuffles_as_good": c["worlds_as_good"], "shuffles": c["worlds"],
                               "answered": c["answered"], "says_it_is_sure_percent": round(c["sure"], 1)}
    for name, d in r["differences"].items():
        out["differences"][name] = {"points": pc(d["points"]), "interval_points": [pc(d["low"]), pc(d["high"])],
                                    "texts_with_another_direction": d["other_direction"]}
    for which, g in r["dating"].items():
        out["dating"][which] = {k: g[k] for k in ("texts", "found", "right_year", "found_by_chance", "window_days")}
    if r.get("hide"):
        out["hide"] = {"texts": r["hide"]["texts"], "passed_the_checker": r["hide"]["passed_the_checker"],
                       "one_round": r["hide"]["one_round"], "most_rounds": r["hide"]["most_rounds"],
                       "mean_length_percent": pc(r["hide"]["mean_length"])}
    if r["power_of_the_date_check"]:
        out["power_of_the_date_check_percent"] = {k: pc(v) for k, v in r["power_of_the_date_check"].items()}
    return out
