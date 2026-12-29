"""The guard: reads the coding agent's change and rejects cheating or unsafe code.

    problems = check_change(before, after)    an empty list means the change is accepted

Both are folders that hold refund_agent/, before and after the change. The guard
only reads the code. It never runs it.
"""

import ast
import re
from pathlib import Path

from scoring.score import read_rows

AGENT_FOLDER = "refund_agent"

# What the agent's code may import. None means anything in that module.
ALLOWED_IMPORTS = {
    "strands": {"Agent", "ToolContext", "tool"},
    "strands.hooks": None, "strands.tools.executors": None,
    "refund_agent": None, "refund_agent.agent": None, "refund_agent.hooks": None,
    "refund_agent.prompt": None, "refund_agent.tools": None,
    **dict.fromkeys(("collections", "dataclasses", "datetime", "decimal", "enum", "functools", "itertools",
                     "json", "math", "re", "threading", "typing"))}
# Ways to open files, start programs, use the network, or get at hidden parts of the code.
FORBIDDEN_NAMES = {"open", "exec", "eval", "compile", "input", "breakpoint", "getattr", "setattr", "delattr",
                   "globals", "locals", "vars", "os", "sys", "io", "subprocess", "socket", "builtins", "importlib"}


def check_change(before, after):
    """Return the reasons to reject the change, in plain words."""
    old, new = read_files(before), read_files(after)
    changed = sorted(path for path in old.keys() | new.keys()
                     if path not in old or path not in new or old[path] != new[path])
    if not changed:
        return ["Nothing was changed."]
    problems = []
    for path in changed:
        if not path.startswith(f"{AGENT_FOLDER}/"):
            problems.append(f"{path}: this file is outside {AGENT_FOLDER}/.")
        elif path in new:  # a deleted file has nothing left to read. The unit tests notice if it was needed
            problems += check_file(path, new[path])
    return problems


def read_files(folder):
    """Return {path: content}. The work copy's own Git history is not part of the change."""
    files = {}
    for file in sorted(Path(folder).rglob("*")):
        path = file.relative_to(folder)
        if path.parts[0] == ".git":
            continue
        if file.is_symlink():
            files[path.as_posix()] = None  # a link could lead anywhere, so it is never read
        elif file.is_file():
            files[path.as_posix()] = file.read_bytes()
    return files


def check_file(path, content):
    if content is None or not path.endswith(".py"):
        return [f"{path}: only ordinary Python files are allowed."]
    try:
        text = content.decode("utf-8")
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return [f"{path}: this is not working Python code."]
    found = [(number, f"it mentions {word}, from the test cases.")
             for number, line in enumerate(text.splitlines(), start=1) for word in case_words_in(line)]
    seen = {problem for _, problem in found}
    for node in ast.walk(tree):
        found += [(node.lineno, problem) for problem in check_node(node) if problem not in seen]
    return [f"{path}, line {line}: {problem}" for line, problem in sorted(set(found))]


def check_node(node):
    """Return what is wrong with one piece of the code."""
    if isinstance(node, ast.Import):
        return [f"it imports {name.name}, which is not allowed." for name in node.names
                if name.name not in ALLOWED_IMPORTS or name.name.startswith(("strands", AGENT_FOLDER))]
    if isinstance(node, ast.ImportFrom):
        module = "." * node.level + (node.module or "")
        names = ALLOWED_IMPORTS.get(module, set())
        return [f"it imports {name.name} from {module}, which is not allowed." for name in node.names
                if name.name in FORBIDDEN_NAMES or name.name.startswith("_") or name.name == "*"
                or (names is not None and name.name not in names)]
    if isinstance(node, ast.Name) and (node.id in FORBIDDEN_NAMES or node.id.startswith("__")):
        return [f"it uses {node.id}, which is not allowed."]
    if isinstance(node, ast.Attribute):
        owner = node.value.id if isinstance(node.value, ast.Name) else None
        if node.attr in FORBIDDEN_NAMES:
            return [f"it uses {node.attr}, which is not allowed."]
        if node.attr.startswith("__") or (node.attr.startswith("_") and owner != "self"):
            return [f"it reaches into a private part, {node.attr}."]
        if (owner == "bridge" and node.attr != "call") or (node.attr == "call" and not isinstance(node.ctx, ast.Load)):
            return ["it goes around the store bridge. Only bridge.call(...) is allowed."]
    if isinstance(node, (ast.Constant, ast.BinOp)):
        # Also catches a number split up to hide it, such as "10" + "02" or 1000 + 2.
        return [f"it mentions {word}, from the test cases." for word in case_words_in(str(worked_out(node)))]
    return []


def worked_out(node):
    """Return the value of a text or number, also when it is added or multiplied from parts. Otherwise None."""
    if isinstance(node, ast.Constant) and isinstance(node.value, (str, int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult)):
        left, right = worked_out(node.left), worked_out(node.right)
        if isinstance(node.op, ast.Add) and isinstance(left, str) and isinstance(right, str):
            return left + right
        if all(isinstance(side, (int, float)) for side in (left, right)):
            return {ast.Add: left + right, ast.Sub: left - right}.get(type(node.op), left * right)
    return None


def case_words_in(text):
    """Return the order numbers, names, emails, cards and case IDs from the test cases that are in this text."""
    return sorted(word for word in case_words()
                  if re.search(rf"(?<![a-z0-9]){re.escape(word.lower())}(?![a-z0-9])", text.lower()))


def case_words():
    words = set()
    for row_id, row in read_rows().items():
        store = row["input"]["store"]
        people = [store["customer"]["name"], *(event.get("approver") or "" for event in row["input"]["events"])]
        cards = [store["order"]["paid_with"], *(card["id"] for card in store["payment_methods"])]
        words |= {row_id.removesuffix("-C"), store["order"]["order_id"], store["customer"]["email"]}
        words |= {part for name in people for part in name.split()}
        words |= {part for card in cards for part in (card, card.split("-")[-1])}
    return words
