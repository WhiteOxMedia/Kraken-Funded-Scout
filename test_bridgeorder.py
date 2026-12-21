"""THE BRIDGE ORDER (updated Dec 15 for one confirmed-push path).

A BUY reaches the bridge only after its phone push succeeds. The scanner
prepares the payload in send_alert, holds it, and _fire_pending_buy calls
_write_confirmed_buy_bridge only after _push_to_phone returns a confirmed
push. The old early SELL write remains guarded by `not is_buy and not gate_notes`.

These are AST assertions because the ordering IS the fix.
"""
import ast
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

PASS, FAIL = 0, 0
lines = []


def check(name, ok, detail=""):
    global PASS, FAIL
    lines.append(("PASS  " if ok else "FAIL  ") + name + "  " + str(detail))
    if ok:
        PASS += 1
    else:
        FAIL += 1


src = Path("background_scanner.py").read_text(encoding="utf-8")
tree = ast.parse(src)


def calls_in(fn):
    out = []

    def walk(node, enclosing=None):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.FunctionDef):
                walk(child, child.name)
                out.append((child.lineno, "def:" + child.name, enclosing))
            elif isinstance(child, ast.Call):
                name = ""
                if isinstance(child.func, ast.Name):
                    name = child.func.id
                elif isinstance(child.func, ast.Attribute):
                    name = child.func.attr
                out.append((child.lineno, name, enclosing))
                walk(child, enclosing)
            else:
                walk(child, enclosing)

    walk(fn)
    return out


fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)
          and n.name == "send_alert")
calls = calls_in(fn)
by_name = lambda n: [(ln, enc) for (ln, nm, enc) in calls if nm == n]

refusals = by_name("_strict_fire_refusal")
writes = by_name("_bridge_write_now")
raw_writes = by_name("write_buy_signal")

check("one decision: send_alert calls the strict gate exactly once",
      len(refusals) == 1, refusals)
refusal_line = refusals[0][0]

check("the early SELL write stays 'not is_buy and not gate_notes'",
      any(isinstance(node, ast.If) and node.lineno < refusal_line
          and "notis_buy" in (ast.get_source_segment(src, node.test) or "").replace(" ", "")
          and "gate_notes" in (ast.get_source_segment(src, node.test) or "")
          for node in ast.walk(fn)))
check("send_alert keeps only the early SELL bridge writer",
      len(writes) == 1 and writes[0][1] is None, writes)
check("write_buy_signal in send_alert is reachable only inside _bridge_write_now",
      len(raw_writes) == 1 and raw_writes[0][1] == "_bridge_write_now", raw_writes)

payload_lines = [n.lineno for n in ast.walk(fn)
                 if isinstance(n, ast.Assign)
                 and any(isinstance(t, ast.Name) and t.id == "_buy_bridge_payload"
                         for t in n.targets)]
msg_lines = [n.lineno for n in ast.walk(fn)
             if isinstance(n, ast.Assign) and n.lineno > refusal_line
             and any(isinstance(t, ast.Name) and t.id == "message"
                     for t in n.targets)]
notify_lines = [ln for (ln, nm, enc) in calls if nm == "notify_big"]
check("BUY: payload is prepared after the fire decision",
      payload_lines and min(payload_lines) > refusal_line, payload_lines[:3])
check("BUY: message and popup come after the payload preparation",
      notify_lines and msg_lines and min(msg_lines) > min(payload_lines)
      and min(notify_lines) > min(payload_lines),
      (payload_lines[:1], msg_lines[:1], notify_lines[:1]))

gate = None
for node in ast.walk(fn):
    if isinstance(node, ast.If):
        seg = (ast.get_source_segment(src, node.test) or "").replace(" ", "")
        if seg == "_book_advisory":
            gate = node
check("BUY: the book objection does NOT return — the fire lands at min size",
      gate is not None and not any(isinstance(s, ast.Return) for s in gate.body))

fire_fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)
               and n.name == "_fire_pending_buy")
fire_calls = calls_in(fire_fn)
push_lines = [ln for (ln, nm, enc) in fire_calls if nm == "_push_to_phone"]
write_lines = [ln for (ln, nm, enc) in fire_calls
               if nm == "_write_confirmed_buy_bridge"]
check("BUY: _fire_pending_buy calls the phone push exactly once",
      len(push_lines) == 1, push_lines)
check("BUY: the confirmed push precedes the bridge write",
      bool(push_lines and write_lines) and min(push_lines) < min(write_lines),
      (push_lines, write_lines))

helper = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)
              and n.name == "_write_confirmed_buy_bridge")
helper_raw = [nm for (ln, nm, enc) in calls_in(helper) if nm == "write_buy_signal"]
check("the bridge row writer passes push_ts and trade_key to write_buy_signal",
      len(helper_raw) == 1
      and "push_ts=push_ts" in ast.get_source_segment(src, helper)
      and "trade_key=trade_key" in ast.get_source_segment(src, helper))
check("the helper writes a BUY row only (never an exit)",
      "\"buy\"" in ast.get_source_segment(src, helper))

print("\n".join(lines))
print(f"\nRESULT: {PASS} passed, {FAIL} failed")
sys.exit(1 if FAIL else 0)
