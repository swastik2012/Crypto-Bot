"""
Automated Security & Vulnerability Audit Check for AetherTrade AI.

Run before every commit or deployment to catch regressions across:
1. Wildcard CORS / unsafe FastAPI docs exposure
2. RBAC & admin-only route protection
3. Frontend XSS/innerHTML & raw localStorage JWT sinks
4. Git tracked secrets, personal strings, or database leaks
"""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent


def run_audit() -> int:
    failures = []

    main_py = (ROOT / "backend" / "main.py").read_text()
    if 'allow_origins=["*"]' in main_py or "allow_origins=['*']" in main_py:
        failures.append("CORS wildcard allow_origins=['*'] detected in backend/main.py")
    if "docs_url=" not in main_py or "openapi_url=" not in main_py:
        failures.append("FastAPI docs_url/openapi_url DEBUG guard missing in backend/main.py")
    if "/api/telemetry/logs" in main_py and "require_admin" not in main_py.split("/api/telemetry/logs")[1].split("\n")[0]:
        failures.append("/api/telemetry/logs must require_admin")

    api_ts = (ROOT / "src" / "services" / "api.ts").read_text()
    if "localStorage.setItem(AUTH_TOKEN_KEY" in api_ts:
        failures.append("Frontend api.ts persists JWT token in localStorage")

    tv_chart = (ROOT / "src" / "components" / "chart" / "TradingViewChart.tsx").read_text()
    if ".innerHTML" in tv_chart:
        failures.append("TradingViewChart.tsx contains .innerHTML sink")

    # Scan tracked git files for accidental secrets, DBs, or personal paths
    tracked = subprocess.check_output(["git", "ls-files"], cwd=ROOT, text=True).splitlines()
    for rel in tracked:
        if rel.endswith((".pdf", ".db", ".sqlite", ".sqlite3", ".key", ".pem")) or rel == "backend/.env":
            failures.append(f"Sensitive/binary file tracked in git: {rel}")
        if rel in ("backend/data/paper_account.json", "backend/data/trade_learnings.json", "backend/data/offline_ml_model.json"):
            failures.append(f"Database file tracked in git: {rel}")
        p = ROOT / rel
        if p.is_file() and rel.endswith((".py", ".ts", ".tsx", ".sh", ".env.example")):
            txt = p.read_text(errors="ignore")
            if re.search(r"AIzaSy[A-Za-z0-9_-]{20}|nvapi-[A-Za-z0-9_-]{20}", txt):
                failures.append(f"Possible real API key found in tracked file: {rel}")
            if "/Users/" in txt and "security_audit.py" not in rel:
                failures.append(f"Personal workstation path (/Users/...) found in tracked file: {rel}")

    if failures:
        print("SECURITY AUDIT FAILED:")
        for f in failures:
            print(f" - {f}")
        return 1

    print(f"SECURITY AUDIT PASSED ({len(tracked)} tracked files checked, 0 vulnerabilities found).")
    return 0


if __name__ == "__main__":
    sys.exit(run_audit())
