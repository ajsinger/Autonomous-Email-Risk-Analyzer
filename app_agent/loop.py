# app_agent/loop.py
import os, time, json, argparse, shutil, uuid
from .agent import analyze_email

INBOX = "samples/inbox"
PROCESSING = "samples/processing"
REPORTS = "reports"

def _ensure_dirs():
    for d in (INBOX, PROCESSING, REPORTS):
        os.makedirs(d, exist_ok=True)

def _claim_file(agent_name: str) -> str | None:
    # Pick a file from INBOX and move it to PROCESSING with a unique suffix (atomic claim)
    for name in sorted(os.listdir(INBOX)):
        src = os.path.join(INBOX, name)
        if not os.path.isfile(src):
            continue
        claimed = f"{name}.__processing__.{agent_name}.{uuid.uuid4().hex}"
        dst = os.path.join(PROCESSING, claimed)
        try:
            os.rename(src, dst)  # atomic on same filesystem
            return dst
        except OSError:
            continue
    return None

def _read_text(path: str) -> str:
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        return f.read()

def _write_report(src_path: str, agent_name: str, report: dict):
    base = os.path.basename(src_path).split(".__processing__.", 1)[0]
    out_json = os.path.join(REPORTS, f"{base}.json")
    out_md = os.path.join(REPORTS, f"{base}.md")
    report = {**report, "agent_name": agent_name, "source_file": base}
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    # tiny human summary file
    with open(out_md, "w", encoding="utf-8") as f:
        f.write(f"# Risk report for {base}\n\n")
        f.write(f"- Agent: **{agent_name}**\n")
        f.write(f"- Verdict: **{report['verdict']}** ({report['risk_score']}/100)\n\n")
        f.write("## Subscores\n")
        for s in report["subscores"]:
            f.write(f"- **{s['name']}**: {s['score']}/100 — {s['reasons'][0] if s['reasons'] else 'n/a'}\n")

def main():
    ap = argparse.ArgumentParser(description="Autonomous loop: watch inbox and process emails.")
    ap.add_argument("--agent_name", required=True, help="Unique name for this agent process.")
    ap.add_argument("--sleep", type=float, default=3.0, help="Seconds to sleep between polls.")
    args = ap.parse_args()

    print(f"[{args.agent_name}] starting loop…")
    _ensure_dirs()

    while True:
        path = _claim_file(args.agent_name)
        if not path:
            time.sleep(args.sleep)
            continue
        try:
            print(f"[{args.agent_name}] processing {os.path.basename(path)}")
            raw = _read_text(path)
            report = analyze_email(raw)
            _write_report(path, args.agent_name, report)
        except Exception as e:
            print(f"[{args.agent_name}] ERROR {e}")
        finally:
            try:
                os.remove(path)
            except Exception:
                pass

if __name__ == "__main__":
    main()
