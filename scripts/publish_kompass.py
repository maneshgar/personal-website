#!/usr/bin/env python3
"""Publish Kompass to maneshgar.com when a new commit lands on its main branch.

Kompass lives in ~/Codes/snp_tracker (a git repo; output/ is not committed). When the
main branch gets a new commit, this copies output/report.html to journal/kompass/index.html,
adds the site's menu bar, day/dark sync and analytics to the copy, then commits and pushes
that one file if the report changed. It only reads from the Kompass project: it never
writes there or runs its code.

Run by hand:   python3 scripts/publish_kompass.py            (publish if main has a new commit)
               python3 scripts/publish_kompass.py --force    (publish the current report now)
               python3 scripts/publish_kompass.py --no-push  (update the local copy only)
The background job (scripts/com.maneshgar.kompass-publish.plist) runs it with --wait
whenever Kompass's git history changes.
"""
import argparse
import datetime
import fcntl
import hashlib
import html
import os
import re
import subprocess
import sys
import time
from pathlib import Path

SITE = Path(__file__).resolve().parent.parent
REPO = Path.home() / "Codes/snp_tracker"
BRANCH = "main"
SRC = REPO / "output/report.html"
DEST = SITE / "journal/kompass/index.html"
URL = "https://maneshgar.com/journal/kompass/"
DESCRIPTION = ("Decision support for stock picking: S&P 500 and Russell 3000 companies ranked by "
               "market value, scored and backtested.")
SHARE_IMAGE = "https://maneshgar.com/images/journal/kompass.jpg"

HEAD = """<!-- source-sha256: {sha} -->
<!-- source-commit: {commit} -->
<link rel="canonical" href="{url}">
<meta name="description" content="{desc}">
<meta property="og:type" content="website">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{desc}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{image}">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" type="image/png" sizes="32x32" href="/favicon-32.png">
<link rel="apple-touch-icon" sizes="180x180" href="/apple-touch-icon.png">
<link rel="stylesheet" href="/css/fonts.css">
<script>
/* Use the day/dark choice from the rest of maneshgar.com. */
(function () {
  var t = null; try { t = localStorage.getItem('theme'); } catch (e) {}
  if (t === 'dark' || t === 'light') document.documentElement.setAttribute('data-theme', t);
})();
</script>
<style>
body { padding-top: 0 !important; }
.site-bar {
  display: flex; align-items: center; gap: 18px; height: 56px;
  margin: 0 calc(-1 * max(16px, env(safe-area-inset-right, 0px))) 24px calc(-1 * max(16px, env(safe-area-inset-left, 0px)));
  padding: 0 max(16px, env(safe-area-inset-right, 0px)) 0 max(16px, env(safe-area-inset-left, 0px));
  background: rgba(76, 92, 102, .96); border-bottom: 1px solid rgba(255, 255, 255, .12);
  font: 14px/20px 'opensans-bold', system-ui, sans-serif; color: #fff;
}
.site-bar-inner { display: flex; align-items: center; gap: 18px; width: 100%; max-width: 1280px; margin: 0 auto; }
.site-bar a { color: #fff; text-decoration: none; }
.site-bar a:hover { color: #C2F6F7; }
.site-bar .site-back { font-size: 12px; letter-spacing: 2px; text-transform: uppercase; }
.site-bar .site-brand { margin-left: auto; font-size: 15px; }
.site-bar button {
  display: inline-flex; align-items: center; justify-content: center; width: 30px; height: 30px; padding: 0;
  border: 1px solid rgba(255, 255, 255, .45); border-radius: 50%; background: transparent; color: #fff; cursor: pointer;
}
.site-bar button:hover { color: #C2F6F7; border-color: #C2F6F7; }
.site-bar svg { width: 15px; height: 15px; }
.site-bar .icon-sun { display: none; }
:root[data-theme="dark"] .site-bar { background: #0F151C; border-bottom-color: #1E2731; }
:root[data-theme="dark"] .site-bar .icon-sun { display: block; }
:root[data-theme="dark"] .site-bar .icon-moon { display: none; }
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) .site-bar { background: #0F151C; border-bottom-color: #1E2731; }
  :root:not([data-theme="light"]) .site-bar .icon-sun { display: block; }
  :root:not([data-theme="light"]) .site-bar .icon-moon { display: none; }
}
@media (max-width: 520px) { .site-bar .site-brand { display: none; } .site-bar button { margin-left: auto; } }
</style>
"""

BAR = """<nav class="site-bar" aria-label="Site">
  <div class="site-bar-inner">
    <a class="site-back" href="/journal/">&larr; Journal</a>
    <a class="site-brand" href="/">Behnam Maneshgar</a>
    <button type="button" aria-label="Switch between light and dark theme" title="Light / dark"><svg class="icon-moon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 14.5A8 8 0 0 1 9.5 4 8 8 0 1 0 20 14.5z"/></svg><svg class="icon-sun" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg></button>
  </div>
</nav>
<script>
(function () {
  var root = document.documentElement;
  document.querySelector('.site-bar button').addEventListener('click', function () {
    var cur = root.getAttribute('data-theme');
    var dark = cur ? cur !== 'dark' : !(window.matchMedia && matchMedia('(prefers-color-scheme: dark)').matches);
    root.setAttribute('data-theme', dark ? 'dark' : 'light');
    try { localStorage.setItem('theme', dark ? 'dark' : 'light'); } catch (e) {}
    window.dispatchEvent(new Event('resize'));  /* let charts redraw in the new colours */
  });
})();
</script>
"""

ANALYTICS = """<script data-goatcounter="https://maneshgar.goatcounter.com/count" async src="https://gc.zgo.at/count.js"></script>
"""


def log(msg):
    print(f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S} {msg}", flush=True)


def notify(msg):
    subprocess.run(["osascript", "-e", f'display notification "{msg}" with title "Kompass"'],
                   check=False, capture_output=True)


def wait_until_stable(path, quiet=20, limit=900):
    """Wait until the file has not changed for `quiet` seconds (the tool may still be writing)."""
    start, last = time.time(), None
    while time.time() - start < limit:
        st = path.stat()
        sig = (st.st_size, st.st_mtime)
        if sig == last:
            return
        last = sig
        time.sleep(quiet)


def build(src_text, sha, commit):
    m = re.search(r"<title>(.*?)</title>", src_text, flags=re.S)
    name = (m.group(1).strip() if m else "") or "Kompass"
    head = (HEAD.replace("{sha}", sha).replace("{commit}", commit).replace("{url}", URL)
            .replace("{title}", name).replace("{desc}", html.escape(DESCRIPTION)).replace("{image}", SHARE_IMAGE))
    title = f"<title>{name} · Behnam Maneshgar</title>"
    out, n = re.subn(r"<title>.*?</title>", lambda m: title + "\n" + head, src_text, count=1, flags=re.S)
    if not n:
        out, n = re.subn(r"</head>", lambda m: title + "\n" + head + "</head>", src_text, count=1)
    out, m = re.subn(r"<body[^>]*>", lambda m: m.group(0) + "\n" + BAR, out, count=1)
    out, k = re.subn(r"</body>", lambda m: ANALYTICS + "</body>", out, count=1)
    if not (n and m and k):
        raise SystemExit("report.html no longer has the expected <title>/<body> tags; not publishing")
    return out


def head_commit():
    """The latest commit on Kompass's main branch (read-only)."""
    r = subprocess.run(["git", "-C", str(REPO), "rev-parse", "--verify", "-q", f"refs/heads/{BRANCH}"],
                       capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def git(*args):
    return subprocess.run(["git", "-C", str(SITE), *args], capture_output=True, text=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wait", action="store_true", help="wait until the report stops changing")
    ap.add_argument("--no-push", action="store_true", help="update the local copy only")
    ap.add_argument("--force", action="store_true", help="publish even if main has no new commit")
    a = ap.parse_args()

    lock = open(SITE / ".git/kompass-publish.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        log("another publish is running; skipping")
        return

    if not SRC.exists():
        log(f"no report at {SRC}")
        return
    commit = head_commit()
    current = DEST.read_text(encoding="utf-8", errors="ignore")[:20000] if DEST.exists() else ""
    if not a.force and commit and f"source-commit: {commit}" in current:
        log(f"no new commit on {BRANCH}; nothing to publish")
        return
    if a.wait:
        wait_until_stable(SRC)

    src = SRC.read_text(encoding="utf-8")
    sha = hashlib.sha256(src.encode()).hexdigest()
    if f"source-sha256: {sha}" in current:
        log(f"new commit {commit[:7]} but the report is unchanged; nothing to publish")
        return

    DEST.parent.mkdir(parents=True, exist_ok=True)
    DEST.write_text(build(src, sha, commit), encoding="utf-8")
    log(f"updated {DEST.relative_to(SITE)} from commit {commit[:7]} ({len(src) // 1024} KB)")
    if a.no_push:
        return

    rel = str(DEST.relative_to(SITE))
    git("add", rel)
    r = git("commit", "-m", f"Kompass: update from {commit[:7]} ({datetime.date.today():%Y-%m-%d})", "--", rel)
    if r.returncode != 0:
        log("commit failed: " + (r.stdout + r.stderr).strip())
        notify("Could not commit the update. See ~/Library/Logs/kompass-publish.log")
        return
    r = git("push", "origin", "HEAD")
    if r.returncode != 0:
        log("push failed: " + r.stderr.strip())
        notify("Could not push the update. See ~/Library/Logs/kompass-publish.log")
        return
    log("pushed; live on maneshgar.com in about a minute")
    notify("Published to maneshgar.com")


if __name__ == "__main__":
    sys.exit(main())
