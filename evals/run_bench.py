"""Runs an agent over the scenarios of the bench and saves one record per audit.

    python -m evals.run_bench --out PATH --phase pilot
    python -m evals.run_bench --out PATH --phase tune
    python -m evals.run_bench --out PATH --phase test --final

The agent is a real model, so this needs the key in ANTHROPIC_API_KEY. The
reader that the agent audits is made up and costs nothing. A saved audit is
not run again, so a stopped run goes on with the same command. --budget is the
most that the agent's own calls may cost in one command. When it is reached, no
further call is sent; the calls that are on their way are still paid.
"""
import argparse
import asyncio
import datetime
import json
import os
import shutil
import subprocess
import tempfile
import threading

from evals import scenarios as bench
from evals import score_bench
from memory_audit import agent, chat
from memory_audit.readers import ALIAS, Fatal
from memory_audit.server import Workspace

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUDGET = {"pilot": 2.0, "tune": 6.0, "test": 6.0}       # US dollars for the agent's own calls, per command
PER_AUDIT = 0.75                                        # one audit stops when the agent's calls have cost this much
DRAWS = 2000                                            # shuffles per test; fewer than the kit's 10,000, to keep an audit short


def git_state():
    """The commit of the code and whether files were changed since. None outside a git checkout."""
    try:
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
        changed = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
        return commit, bool(changed)
    except (OSError, subprocess.CalledProcessError):
        return None, False


def pick(all_scenarios, phase, only=None):
    if only:
        return [s for s in all_scenarios if s["id"] in only]
    if phase == "pilot":                                # the second tuning folder of three kinds of reader
        return [s for s in all_scenarios if s["split"] == "tune" and s["kind"] != "few" and s["layout"] != "ready" and not s["messy"]]
    return [s for s in all_scenarios if s["split"] == phase]


def metered(call_model, spent, budget_usd, lock):
    """The model call with a shared count of the money, so that all audits of a command stop at one limit."""
    def call(model, system, messages, tools, max_tokens=8000):
        with lock:
            if spent[0] >= budget_usd:
                raise Fatal(f"the spending limit of ${budget_usd:.2f} for the agent's calls was reached")
        answer = call_model(model, system, messages, tools, max_tokens)
        with lock:
            spent[0] += chat.dollars(model, answer.get("usage") or {})
        return answer
    return call


async def one_audit(scenario, system, short, call_model, work):
    """Build the scenario's files, let the agent audit them, and return the record with what the bench knows."""
    folder = os.path.join(work, f"{scenario['id']}__{system}__{short}")
    for path in (folder, folder + "_truth"):
        shutil.rmtree(path, ignore_errors=True)
    signal, truth = bench.build(scenario, folder)
    workspace = Workspace(folder, bench.reader_for(scenario, signal), "made-up-reader", granted_usd=bench.GRANTED,
                          approver=bench.person_for(scenario), draws=DRAWS)
    record = await agent.audit_with_agent(call_model, ALIAS.get(short, short), system, workspace, max_agent_usd=PER_AUDIT)
    case = workspace.audit.case if workspace.audit else None
    record.update(scenario=scenario, scenario_id=scenario["id"], model_short=short, loaded=bench.loaded(case, truth),
                  group_used=bool(case and case.group), limit_usd=bench.LIMITS[scenario["budget"]])
    return record


async def run(out, phase, make_caller, chosen, systems, models, budget_usd, parallel=4, work=None, say=print, settings=None):
    """Run every missing (scenario, system, model) of the phase. Returns the reason for an early stop, or None.

    make_caller(scenario, system, model) returns the function that asks the agent's model. It is called once per audit.
    The made-up files of the audits go into `work`, or into a temporary folder that is removed at the end.
    """
    if work is None:
        with tempfile.TemporaryDirectory(prefix="memory-audit-bench-") as folder:
            return await run(out, phase, make_caller, chosen, systems, models, budget_usd, parallel, folder, say, settings)
    records_dir = os.path.join(out, phase, "records")
    os.makedirs(records_dir, exist_ok=True)
    gate, spent, lock, stop = asyncio.Semaphore(parallel), [0.0], threading.Lock(), {"reason": None}
    commit, changed = git_state()

    async def job(scenario, system, short):
        path = os.path.join(records_dir, f"{scenario['id']}__{system}__{short}.json")
        if os.path.exists(path):
            return
        async with gate:
            if stop["reason"]:
                return
            record = await one_audit(scenario, system, short, metered(make_caller(scenario, system, short), spent, budget_usd, lock), work)
            if record["status"] == "error":             # no connection, a refused key, or the spending limit
                stop["reason"] = stop["reason"] or record.get("error")
                return
            record.update(phase=phase, commit=commit, uncommitted_changes=changed, settings=settings or {},
                          finished=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"))
            with open(path + ".part", "w", encoding="utf-8") as f:
                json.dump(record, f, indent=1, default=str)
            os.replace(path + ".part", path)
            say(score_bench.line(record) + f"   agent ${record['usd']:.4f}, total ${spent[0]:.2f}")

    await asyncio.gather(*(job(s, system, short) for s in chosen for short in models for system in systems))
    return stop["reason"]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", required=True, help="folder for the records; one subfolder per phase")
    parser.add_argument("--phase", required=True, choices=["pilot", "tune", "test"])
    parser.add_argument("--final", action="store_true", help="needed for --phase test, which is meant to be run once")
    parser.add_argument("--allow-uncommitted", action="store_true")
    parser.add_argument("--systems", default=",".join(agent.SYSTEMS))
    parser.add_argument("--models", default="haiku,sonnet", help="the models that run the audit as the agent, comma separated")
    parser.add_argument("--budget", type=float, default=None, help="spending limit of this command for the agent's calls, in US dollars")
    parser.add_argument("--parallel", type=int, default=4)
    parser.add_argument("--only", default=None, help="comma separated scenario ids, for a closer look")
    parser.add_argument("--effort", default="low", choices=["low", "medium", "high"])
    args = parser.parse_args()
    systems, models = args.systems.split(","), args.models.split(",")
    unknown = [m for m in models if m not in ALIAS] + [s for s in systems if s not in agent.SYSTEMS]
    if unknown:
        raise SystemExit(f"Not known: {', '.join(unknown)}. Models: {', '.join(ALIAS)}. Systems: {', '.join(agent.SYSTEMS)}.")
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not key:
        raise SystemExit("ANTHROPIC_API_KEY is not set. In the same Terminal window run\n"
                         "    read -s ANTHROPIC_API_KEY && export ANTHROPIC_API_KEY\n"
                         "paste the key, press Enter, and start this command again.")
    if args.phase == "test":
        if not args.final:
            raise SystemExit("The held-out half is meant to be run once, after all tuning is done. Add --final to run it.")
        if git_state()[1] and not args.allow_uncommitted:
            raise SystemExit("Files differ from the last commit. Commit first, so that the results belong to one commit.")
    chosen = pick(bench.scenarios(), args.phase, set(args.only.split(",")) if args.only else None)
    budget = args.budget if args.budget is not None else BUDGET[args.phase]
    print(f"{args.phase}: {len(chosen)} scenarios x {len(systems)} systems x {len(models)} models, limit ${budget:.2f} for the agent's calls")
    api = chat.ApiChat(key, effort=args.effort)
    reason = asyncio.run(run(args.out, args.phase, lambda *job: api, chosen, systems, models, budget,
                             parallel=args.parallel, settings={"effort": args.effort}))
    records = score_bench.load(os.path.join(args.out, args.phase, "records"))
    if records:
        summary = score_bench.summarise(records)
        print("\n" + score_bench.to_markdown(summary))
        print(f"Cost of the agent's calls in the saved audits: ${sum(r['total_agent_usd'] for r in summary['configs']):.2f}")
        if args.phase == "pilot":
            for model in models:
                costs = [r["usd"] for r in records if r["model_short"] == model]
                if costs:
                    print(f"At this cost per audit, one half of the bench (12 scenarios, {len(systems)} systems) "
                          f"would cost about ${sum(costs) / len(costs) * 12 * len(systems):.2f} with {model}.")
    if reason:
        raise SystemExit(f"Stopped early: {reason}\nSaved audits are kept. Start the same command again to go on.")


if __name__ == "__main__":
    main()
