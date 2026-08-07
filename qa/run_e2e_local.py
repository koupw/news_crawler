#!/usr/bin/env python3
"""Local fake-source e2e QA (Todo 11a).

Starts a local HTTP server serving qa/fixtures/, writes/selects the fake
sources TOML (preferring the committed qa/fake-sources.toml on port 8765),
runs ``uv run python -m news_digest --dry-run`` against it, then asserts on
data/digest.html:

1. All three sections render (agent / stock / world).
2. Each section contains exactly 10 items (top-10 cap).
3. Title dedup is effective: each duplicated title appears exactly once.
4. Missing pubDate renders the em-dash placeholder "—" (exactly once per
   section — the undated duplicate is deduped away).
5. No empty-section placeholder.

Usage (from repo root)::

    uv run python qa/run_e2e_local.py

Exit code 0 = all assertions pass; 1 = any assertion failed.
"""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "qa" / "fixtures"
COMMITTED_TOML = ROOT / "qa" / "fake-sources.toml"
DEFAULT_PORT = 8765
DIGEST = ROOT / "data" / "digest.html"
EVIDENCE = ROOT / "qa" / "evidence"

SECTION_TITLES = ["AI/Agent 十大新闻", "A股十大新闻", "世界十大新闻"]
# (title, url) pairs injected twice in each fixture feed (same title, diff URL)
DUP_TITLES = [
    "New GPT-5 Released with Multimodal Reasoning",
    "沪指午后翻红收复3300点",
    "联合国安理会通过新一轮停火决议",
    "Rumored Open-Source Reasoning Model Leaks",
    "某头部券商拟发行300亿元公司债",
    "多国科学家联合启动深海探测计划",
]

FAILURES: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    status = "PASS" if cond else "FAIL"
    print(f"  [{status}] {name}" + (f" — {detail}" if detail else ""))
    if not cond:
        FAILURES.append(name)


def is_port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_for_server(port: int, timeout: float = 10.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.5)
            if s.connect_ex(("127.0.0.1", port)) == 0:
                return True
        time.sleep(0.2)
    return False


def section_item_rows(soup: object) -> dict[str, list]:
    """Map section title -> list of item <tr> elements (border-bottom rows)."""
    from bs4 import BeautifulSoup

    assert isinstance(soup, BeautifulSoup)
    headers: list[tuple[str, object]] = []
    for tr in soup.find_all("tr"):
        td = tr.find("td")
        if td and td.get_text(strip=True) in SECTION_TITLES:
            headers.append((td.get_text(strip=True), tr))

    sections: dict[str, list] = {}
    for i, (title, tr) in enumerate(headers):
        rows: list[object] = []
        for sib in tr.find_all_next("tr"):
            if sib.find("td") and sib.find("td").get_text(strip=True) in SECTION_TITLES:
                break
            if "border-bottom" in (sib.get("style") or ""):
                rows.append(sib)
        sections[title] = rows
    return sections


def main() -> int:
    from bs4 import BeautifulSoup

    print(f"repo root: {ROOT}")

    # ---- 1. pick port + sources toml ----
    if is_port_free(DEFAULT_PORT):
        port = DEFAULT_PORT
        toml_path = COMMITTED_TOML
        print(f"port {DEFAULT_PORT} free → using committed {COMMITTED_TOML.name}")
    else:
        port = pick_free_port()
        toml_path = Path(tempfile.gettempdir()) / f"fake-sources-{port}.toml"
        toml_path.write_text(
            COMMITTED_TOML.read_text(encoding="utf-8").replace(str(DEFAULT_PORT), str(port)),
            encoding="utf-8",
        )
        print(f"port {DEFAULT_PORT} busy → temp toml {toml_path} on port {port}")

    # ---- 2. start http server ----
    server = subprocess.Popen(
        [
            sys.executable, "-m", "http.server", str(port),
            "--bind", "127.0.0.1", "-d", str(FIXTURES),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    print(f"http.server pid={server.pid} port={port} dir={FIXTURES}")
    if not wait_for_server(port):
        print("ERROR: http server did not come up")
        server.kill()
        return 1

    # ---- 3. run CLI dry-run against fake sources ----
    env = dict(os.environ)
    env["SOURCES_FILE"] = str(toml_path)
    proc = subprocess.run(
        ["uv", "run", "python", "-m", "news_digest", "--dry-run"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,  # exit code asserted below (manual check, not exception-based)
    )
    cli_out = (proc.stdout or "") + (proc.stderr or "")
    print("--- CLI output ---")
    print(cli_out.strip() or "(no output)")
    print("--- end CLI output ---")
    check("CLI dry-run exit code 0", proc.returncode == 0, f"exit={proc.returncode}")
    check("digest.html written", DIGEST.exists())

    # ---- 4. assertions on rendered HTML ----
    html_text = DIGEST.read_text(encoding="utf-8") if DIGEST.exists() else ""
    soup = BeautifulSoup(html_text, "html.parser")

    check("no empty-section placeholder", "本类暂无可用内容" not in html_text)

    sections = section_item_rows(soup)
    check(
        "all 3 sections rendered",
        all(t in sections for t in SECTION_TITLES),
        f"found: {list(sections)}",
    )
    for title in SECTION_TITLES:
        n = len(sections.get(title, []))
        check(f"section '{title}' has exactly 10 items", n == 10, f"count={n}")

    for dup in DUP_TITLES:
        n = html_text.count(dup)
        check(f"dedup: '{dup}' appears exactly once", n == 1, f"count={n}")

    for title in SECTION_TITLES:
        rows = sections.get(title, [])
        em = sum(
            1
            for r in rows
            if (r.find_all("td")[-1].get_text(strip=True) if r.find_all("td") else "") == "—"
        )
        check(f"section '{title}' renders undated item as '—'", em == 1, f"count={em}")

    # ---- 5. keep evidence copy ----
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    if DIGEST.exists():
        shutil.copy2(DIGEST, EVIDENCE / "fake-sources-digest.html")
        print(f"evidence saved: {EVIDENCE / 'fake-sources-digest.html'}")

    # ---- 6. cleanup ----
    server.terminate()
    try:
        server.wait(timeout=5)
    except subprocess.TimeoutExpired:
        server.kill()
    if toml_path != COMMITTED_TOML and toml_path.exists():
        toml_path.unlink()
    print(f"http server stopped (pid {server.pid})")

    print(f"\nRESULT: {'ALL PASS' if not FAILURES else f'{len(FAILURES)} FAILURE(S): {FAILURES}'}")
    return 0 if not FAILURES else 1


if __name__ == "__main__":
    sys.exit(main())
