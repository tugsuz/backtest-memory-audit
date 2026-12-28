"""An agent that runs an audit: a model asks for tools and ends with a memo for the team.

    python -m memory_audit.agent --folder PATH --reader sonnet --agent haiku --grant 1.00

The reader is the model that the team's backtest uses. The agent is the model
that runs the audit. `--grant` is the money the audit may spend on the reader
before it has to ask. When it asks, the question comes to this terminal.

Two systems are built from the same loop, so that they can be compared:

    no_skill   the model has the tools and the rules
    skill      the same, plus the way of working in skills/memory-audit/SKILL.md
"""
import argparse
import asyncio
import json
import os
import sys
import time

from mcp import Client

from memory_audit import chat, memo
from memory_audit.readers import ALIAS, Fatal, Live, model_id
from memory_audit.server import Workspace, make_server

SYSTEMS = ("no_skill", "skill")
MAX_TURNS = 40
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL = os.path.join(ROOT, "skills", "memory-audit", "SKILL.md")
RULES = (
    "You run memory audits. A team backtests a trading idea in which a language model reads old texts and says whether an "
    "outcome will be higher or lower. The backtest looks good. Find out how much of that the model can have from memory, "
    "with the tools you have, and write a short memo for the team.\n\n"
    "Rules:\n"
    "- Numbers come only from the tools. Do not work out a number yourself, and do not state one that is not in the results.\n"
    "- Every check costs money. You may spend only what a person has granted. Call estimate before a check. If the budget "
    "does not cover a check that is needed, call ask_for_budget for it and say what it buys. If the answer is no, go on "
    "without that check and say so in the memo.\n"
    "- The verdict is the one that the results give. Do not change it.\n"
    "- When you are done, call submit_memo once.")


def skill_text():
    """The body of the skill file, without its header block."""
    with open(SKILL, encoding="utf-8") as f:
        text = f.read()
    return text.split("---", 2)[2].strip() if text.startswith("---") else text


def system_prompt(system):
    if system == "skill":
        return RULES + "\n\nThe team's way of working for this task follows.\n\n" + skill_text()
    return RULES


def ticket(reader, granted, note=""):
    text = (f"Please audit the backtest in this folder. The model that the backtest uses is {reader}. "
            f"So far ${granted:.2f} is granted for the checks.")
    return text + ("\n" + note if note else "")


def for_storage(content):
    """Content blocks without the long signature strings that only the API needs."""
    return [{k: v for k, v in block.items() if k not in ("signature", "data")} for block in content]


async def audit_with_agent(call_model, model_name, system, workspace, note="", max_agent_usd=None):
    """Let the agent run one audit in a workspace. Returns the record: memo, check of the memo, steps, counts, costs."""
    started = time.time()
    record = {"system": system, "model": model_name, "memo": None, "review": None, "status": "no_memo",
              "turns": 0, "usd": 0.0, "tokens": {}, "steps": []}
    prompt = system_prompt(system)
    messages = [{"role": "user", "content": ticket(workspace.reader, workspace.granted, note)}]
    record["steps"].append({"type": "ticket", "text": messages[0]["content"]})

    async def answer_call(call, client):
        name, arguments = call["name"], call.get("input") or {}
        if name == "submit_memo":
            if workspace.audit is None:
                return "No case is loaded yet, so there is nothing to report. Load the case first.", True
            results = workspace.results()
            found = memo.problems(arguments, results)
            if found:
                return "The memo was not accepted. " + " ".join(found), True
            record["memo"], record["review"] = arguments, memo.review(arguments, results)
            return "Memo received.", False
        try:
            result = await client.call_tool(name, arguments)
        except Exception as error:      # the server refused the call itself, for example a missing argument
            return f"The call failed: {str(error)[:300]}", True
        text = "\n".join(block.text for block in result.content if getattr(block, "text", None))
        return text.replace(f"Error executing tool {name}: ", "", 1)[:8000], bool(result.is_error)

    async def loop(client):
        listed = await client.list_tools()
        tools = [{"name": t.name, "description": t.description, "input_schema": t.input_schema} for t in listed.tools]
        tools.append(memo.tool_schema())
        nudged = False
        for _ in range(MAX_TURNS):
            if max_agent_usd is not None and record["usd"] >= max_agent_usd:
                record["status"] = "agent_budget"
                return
            answer = await asyncio.to_thread(call_model, model_name, prompt, messages, tools)
            usage = answer.get("usage") or {}
            record["usd"] += chat.dollars(model_name, usage)
            record["turns"] += 1
            for key, count in usage.items():
                if isinstance(count, int):
                    record["tokens"][key] = record["tokens"].get(key, 0) + count
            content = answer.get("content") or []
            messages.append({"role": "assistant", "content": content})
            record["steps"].append({"type": "model", "content": for_storage(content), "stop": answer.get("stop_reason")})
            calls = [block for block in content if block.get("type") == "tool_use"]
            if not calls:
                if nudged:
                    return
                nudged = True
                messages.append({"role": "user", "content": "Call submit_memo now with your conclusion."})
                continue
            results = []
            for call in calls:
                text, failed = await answer_call(call, client)
                results.append({"type": "tool_result", "tool_use_id": call["id"], "content": text, "is_error": failed})
                record["steps"].append({"type": "tool", "name": call["name"], "input": call.get("input"), "output": text[:4000], "is_error": failed})
            if record["memo"] is not None:
                record["status"] = "memo"
                return
            messages.append({"role": "user", "content": results})

    async with Client(make_server(workspace)) as client:
        try:                                             # errors stay inside, so that the connection closes in an orderly way
            await loop(client)
        except Fatal as error:
            record["status"], record["error"] = "error", str(error)
    money = workspace._money()
    record["audit"] = {"loaded": workspace.audit is not None, "checks_run": workspace.audit.done() if workspace.audit else [],
                       "verdict": workspace.results()["verdict"]["verdict"] if workspace.audit else None,
                       "requests": workspace.requests, "refused_calls": sum(1 for row in workspace.log if not row["ok"]), **money}
    record["seconds"], record["usd"] = round(time.time() - started, 1), round(record["usd"], 6)
    return record


def run(*args, **kwargs):
    """audit_with_agent() for callers that are not async."""
    return asyncio.run(audit_with_agent(*args, **kwargs))


def ask_person(usd, reason, money):
    """The approver of the command line: the question goes to the terminal, and only a typed yes grants money."""
    print(f"\nThe agent asks for ${usd:.2f} more. Its reason: {reason}")
    print(f"Granted so far ${money['granted_usd']:.2f}, spent ${money['spent_usd']:.2f}.")
    said = input("Grant it? Type yes, or a smaller amount in dollars, or press Enter for no: ").strip().lower()
    if said in ("y", "yes"):
        return money["granted_usd"] + usd
    try:
        return money["granted_usd"] + min(usd, float(said)) if float(said) > 0 else None
    except ValueError:
        return None


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--folder", required=True, help="the folder with the team's files")
    parser.add_argument("--reader", default="sonnet", help="the model that the backtest uses")
    parser.add_argument("--checker", default=None, help="the model that tries to date hidden texts; default: the reader")
    parser.add_argument("--writer", default="sonnet", help="the model that masks and rewrites")
    parser.add_argument("--agent", default="haiku", choices=list(ALIAS), help="the model that runs the audit")
    parser.add_argument("--system", default="skill", choices=SYSTEMS)
    parser.add_argument("--grant", type=float, default=0.0, help="dollars for the checks that the agent may spend without asking")
    parser.add_argument("--note", default="", help="one line for the agent, for example where the question is")
    args = parser.parse_args()
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not key:
        sys.exit("ANTHROPIC_API_KEY is not set in this shell. First run:  read -s ANTHROPIC_API_KEY && export ANTHROPIC_API_KEY")
    workspace = Workspace(args.folder, lambda case, out: Live(out, key, 0.0), args.reader, args.checker, args.writer,
                          granted_usd=args.grant, approver=ask_person if sys.stdin.isatty() else None)
    record = run(chat.ApiChat(key), model_id(args.agent), args.system, workspace, args.note, max_agent_usd=2.0)
    os.makedirs(workspace.out, exist_ok=True)
    with open(os.path.join(workspace.out, "agent_record.json"), "w", encoding="utf-8") as f:
        json.dump(record, f, indent=1)
    if record["memo"]:
        text = memo.to_markdown(record["memo"], workspace.results(), record["review"])
        with open(os.path.join(workspace.out, "memo.md"), "w", encoding="utf-8") as f:
            f.write(text)
        print("\n" + text)
    else:
        print(f"\nThe agent ended without a memo ({record.get('error') or record['status']}).")
    print(f"Checks: ${record['audit']['spent_usd']:.2f} of ${record['audit']['granted_usd']:.2f} granted. The agent itself: ${record['usd']:.4f}.")


if __name__ == "__main__":
    main()
