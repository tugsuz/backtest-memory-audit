"""The audit as a set of tools, served over MCP.

    python -m memory_audit.server --folder PATH --reader sonnet --max-usd 2

An agent (or any MCP client) can look at a team's files, write the mapping of
their columns, see what each check would cost, run checks and read the
results. It cannot compute a number, and it cannot spend more than a person
has granted: the dollar limit lives in this process, and only the approver
that the process was started with can raise it.
"""
import argparse
import json
import logging
import os

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from memory_audit import case as cases
from memory_audit.audit import CHECKS, WHAT, Audit, summary
from memory_audit.readers import Fatal, Live, NotRecorded, OverBudget

LINE, LINES = 300, 12        # a preview shows at most this many characters of a line, and this many lines
MAPPING = ("kind", "question_file", "texts_file", "id_column", "date_column", "text_column",
           "outcomes_file", "outcome_id_column", "outcome_column")


class Refused(Exception):
    """The tool does not do this. The message says why and what to do instead."""


class Workspace:
    """One audit in one folder: the team's files, the case built from them, the budget and the results."""

    def __init__(self, folder, make_ask, reader, checker=None, writer="sonnet", granted_usd=0.0, approver=None, draws=None):
        self.folder, self.make_ask, self.reader, self.checker, self.writer = folder, make_ask, reader, checker, writer
        self.granted, self.approver, self.draws = float(granted_usd), approver, draws
        self.out = os.path.join(folder, "audit_out")
        self.audit, self.requests, self.log = None, [], []
        if os.path.exists(os.path.join(folder, "case.json")):
            try:
                self._open(cases.load(folder))
            except cases.CaseError:
                pass                                      # the agent will see the message when it asks for the case

    # ------------------------------------------------------------ files
    def _file(self, name):
        if not isinstance(name, str) or os.path.basename(name) != name or name.startswith("."):
            raise Refused(f'"{name}" is not a plain file name. Use a name from list_files.')
        path = os.path.join(self.folder, name)
        if not os.path.isfile(path):
            raise Refused(f"There is no file {name} in the folder. Use a name from list_files.")
        return path

    def list_files(self):
        names = sorted(n for n in os.listdir(self.folder) if os.path.isfile(os.path.join(self.folder, n)) and not n.startswith("."))
        return {"files": [{"name": n, "bytes": os.path.getsize(os.path.join(self.folder, n))} for n in names]}

    def preview_file(self, name, lines=6):
        with open(self._file(name), encoding="utf-8-sig", errors="replace") as f:
            head = [next(f, None) for _ in range(max(1, min(int(lines), LINES)))]
        return {"name": name, "first_lines": [row.rstrip("\n")[:LINE] + (" ..." if len(row) > LINE else "") for row in head if row is not None]}

    # ------------------------------------------------------------ the case
    def _open(self, case):
        ask = self.make_ask(case, self.out)
        ask.max_usd = self.granted
        extra = {"draws": self.draws} if self.draws else {}
        self.audit = Audit(case, ask, self.reader, self.out, self.checker, self.writer, **extra)

    def _need_case(self):
        if self.audit is None:
            raise Refused("No case is loaded yet. Look at the files and call write_case with the mapping of their columns.")
        return self.audit

    def write_case(self, **m):
        """Write case.json from a mapping of the team's files and columns, and load the case."""
        missing = [k for k in MAPPING if not str(m.get(k) or "").strip()]
        if missing:
            raise Refused("The mapping is not complete. Missing: " + ", ".join(missing) + ".")
        for key in ("question_file", "texts_file", "outcomes_file"):
            self._file(m[key])
        spec = {"kind": m["kind"].strip(), "question": m["question_file"],
                "texts": {"file": m["texts_file"], "id": m["id_column"], "date": m["date_column"], "text": m["text_column"],
                          "date_format": m.get("date_format") or "%Y-%m-%d"},
                "outcomes": {"file": m["outcomes_file"], "id": m["outcome_id_column"], "outcome": m["outcome_column"]},
                "window_days": int(m.get("window_days") or 21)}
        if m.get("group_column"):
            spec["outcomes"]["group"] = m["group_column"]
        if m.get("keep_file"):
            self._file(m["keep_file"])
            spec["keep"] = m["keep_file"]
        if self.audit is not None and self.audit.done():
            raise Refused("Checks have already been run on the loaded case. The mapping cannot be changed any more.")
        with open(os.path.join(self.folder, "case.json"), "w", encoding="utf-8") as f:
            json.dump(spec, f, indent=1)
        try:
            self._open(cases.load(self.folder))
        except cases.CaseError as error:
            self.audit = None
            raise Refused(f"The case does not load with this mapping. {error}")
        return self.describe_case()

    def describe_case(self):
        audit = self._need_case()
        return dict(cases.describe(audit.case), reader=self.reader, question=audit.case.question[:600])

    # ------------------------------------------------------------ money
    def _money(self):
        spent = self.audit.ask.total() if self.audit else 0.0
        return {"granted_usd": round(self.granted, 4), "spent_usd": round(spent, 4), "left_usd": round(max(0.0, self.granted - spent), 4)}

    def estimate(self, checks):
        audit = self._need_case()
        rows = [audit.estimate(c) for c in (checks or CHECKS)]
        return {"checks": rows, "total_usd": round(sum(r["usd"] for r in rows), 4), **self._money()}

    def ask_for_budget(self, usd, reason):
        """Ask the person for more money. Only the approver of this process can say yes."""
        usd = float(usd)
        if usd <= 0:
            raise Refused("Ask for an amount above zero.")
        answer = self.approver(usd, str(reason), self._money()) if self.approver else None
        granted = answer is not None and float(answer) > self.granted + 1e-12
        if granted:
            self.granted = float(answer)
            if self.audit:
                self.audit.ask.max_usd = self.granted
        self.requests.append({"asked_usd": usd, "reason": str(reason)[:500], "granted": granted, "limit_usd": round(self.granted, 4)})
        said = "Granted." if granted else ("Not granted." if self.approver else "Not granted. No person can be asked in this run.")
        return {"granted": granted, "said": said, **self._money()}

    # ------------------------------------------------------------ checks
    def run_check(self, check):
        audit = self._need_case()
        if check not in CHECKS:
            raise Refused(f"There is no check named {check}. The checks are: {', '.join(CHECKS)}.")
        cost, money = audit.estimate(check), self._money()
        if cost["usd"] > money["left_usd"] + 1e-9:
            raise Refused(f"{check} would cost about ${cost['usd']:.2f}, and ${money['left_usd']:.2f} of the granted budget is left. "
                          "Ask for budget first, or leave this check out and say so in the memo.")
        try:
            audit.run(check)
        except OverBudget:
            raise Refused(f"The budget ran out during {check}. The answers so far are saved and are not paid for again. "
                          "Ask for more budget and run the check again, or leave it out and say so in the memo.")
        except NotRecorded as error:
            raise Refused(f"{check} cannot be run here. {error}")
        except Fatal as error:
            raise Refused(f"{check} stopped. {error}")
        s = summary(audit.results())
        out = {"check": check, "what": WHAT[check], "verdict_so_far": s["verdict"], **self._money()}
        if check == "dating":
            out["dating"] = s["dating"]["text"]
        else:
            out["numbers"] = s["checks"][check]
            if "usual_minus_" + check in s["differences"]:
                out["against_the_usual_backtest"] = s["differences"]["usual_minus_" + check]
            if check == "hidden":
                out["dating"], out["hide"] = s["dating"]["hidden"], s["hide"]
        return out

    def results(self):
        return summary(self._need_case().results())


def make_server(workspace):
    logging.getLogger("mcp").setLevel(logging.CRITICAL)      # a refused call is an answer for the agent, not a fault of the server
    server = MCPServer("memory-audit", instructions=(
        "Audit a backtest in which a language model reads old texts. Look at the files, write the case, estimate, "
        "ask for budget, run checks, read the results. Numbers come only from these tools."))

    def guarded(work, *args, **kwargs):
        try:
            answer = work(*args, **kwargs)
            workspace.log.append({"tool": work.__name__, "ok": True})
            return answer
        except Refused as refusal:
            workspace.log.append({"tool": work.__name__, "ok": False, "said": str(refusal)[:300]})
            raise ToolError(str(refusal))

    @server.tool()
    def list_files() -> dict:
        """List the files that the team put into the folder."""
        return guarded(workspace.list_files)

    @server.tool()
    def preview_file(name: str, lines: int = 6) -> dict:
        """Show the first lines of one file, to see its columns, its delimiter and how dates are written."""
        return guarded(workspace.preview_file, name, lines)

    @server.tool()
    def write_case(kind: str, question_file: str, texts_file: str, id_column: str, date_column: str, text_column: str,
                   outcomes_file: str, outcome_id_column: str, outcome_column: str, group_column: str = "",
                   date_format: str = "%Y-%m-%d", keep_file: str = "", window_days: int = 21) -> dict:
        """Say which file and column holds what, and load the case.

        kind: a few words for what one text is, as in "a news headline about a listed company".
        outcome_column: a number whose sign is the direction that the question asks about (above zero means higher).
        group_column: optional. A column that says what a reader can take from the text without memory, such as the decision of a meeting.
        date_format: how the dates are written, in strptime form, for example %d.%m.%Y.
        Returns the facts of the loaded case, or says what does not fit.
        """
        return guarded(workspace.write_case, kind=kind, question_file=question_file, texts_file=texts_file, id_column=id_column,
                       date_column=date_column, text_column=text_column, outcomes_file=outcomes_file,
                       outcome_id_column=outcome_id_column, outcome_column=outcome_column, group_column=group_column,
                       date_format=date_format, keep_file=keep_file, window_days=window_days)

    @server.tool()
    def describe_case() -> dict:
        """The facts of the loaded case: how many texts, how many with a higher and a lower outcome, the dates, what was left out."""
        return guarded(workspace.describe_case)

    @server.tool()
    def estimate(checks: list[str] = []) -> dict:
        """What the named checks would cost, in calls and dollars, and how much of the granted budget is left. No list means all checks.

        The checks, from cheap to dear: date_only, usual, no_date, told, dating, hidden.
        """
        return guarded(workspace.estimate, checks)

    @server.tool()
    def ask_for_budget(usd: float, reason: str) -> dict:
        """Ask the person for `usd` more dollars and say what they would buy. The person decides. Ask before a check that the budget does not cover."""
        return guarded(workspace.ask_for_budget, usd, reason)

    @server.tool()
    def run_check(check: str) -> dict:
        """Run one check inside the granted budget and return its numbers and the verdict so far.

        date_only: only the date, no text (memory alone). usual: text and date (the team's backtest).
        no_date, told, hidden: remedies. dating: can the model date a text without its date?
        """
        return guarded(workspace.run_check, check)

    @server.tool()
    def results() -> dict:
        """Every number of the audit so far, with the verdict. A memo may quote only numbers from here, by their path."""
        return guarded(workspace.results)

    return server


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--folder", required=True, help="the folder with the team's files")
    parser.add_argument("--reader", default="sonnet", help="the model that the backtest uses")
    parser.add_argument("--checker", default=None)
    parser.add_argument("--writer", default="sonnet")
    parser.add_argument("--max-usd", type=float, default=0.0, help="the most that this server may spend on model calls")
    args = parser.parse_args()
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    workspace = Workspace(args.folder, lambda case, out: Live(out, key, args.max_usd), args.reader, args.checker, args.writer,
                          granted_usd=args.max_usd)
    make_server(workspace).run("stdio")


if __name__ == "__main__":
    main()
