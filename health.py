import argparse
import fcntl
import json
import math
import os
import re
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

API_UNIT = "p3-webapp-api.service"
API_HEALTH = "http://127.0.0.1:17844/health"
METRICS = "http://127.0.0.1:20247"
DEFAULT_STATE_DIR = Path.home() / ".local/state/p3-webapp"
URL_PATTERN = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")


def report(message):
    print(message, flush=True)


def fetch_json(url, timeout):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    request = urllib.request.Request(url, headers={"User-Agent": "p3-webapp-monitor/2"})
    with opener.open(request, timeout=timeout) as response:
        return json.load(response)


def atomic_write(path, contents):
    if path.exists() and path.read_text() == contents:
        return

    descriptor, temporary = tempfile.mkstemp(prefix="." + path.name, dir=path.parent)
    try:
        with os.fdopen(descriptor, "w") as handle:
            handle.write(contents)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def read_text(path):
    try:
        return path.read_text().strip()
    except OSError:
        return ""


def record(state, key, healthy, now, detail):
    item = state.setdefault(key, {})
    previous = item.get("healthy")
    if healthy:
        if previous is False:
            duration = now - item.get("failed_since", now)
            report(f"{key}: recovered after {duration:.0f}s")
        item.update(healthy=True, failures=0, failed_since=None)
    else:
        if previous is not False:
            report(f"{key}: unhealthy: {detail}")
            item["failed_since"] = now
        item.update(healthy=False, failures=item.get("failures", 0) + 1)

    item["detail"] = detail
    return item


def clean_entry(item):
    for field in ("last_restart", "failed_since"):
        value = item.get(field)
        if not isinstance(value, (int, float)) or not math.isfinite(value):
            item.pop(field, None)

    if item.get("healthy") is False and "failed_since" not in item:
        item.pop("healthy")
        item["failures"] = 0

    if not isinstance(item.get("failures", 0), int) or item.get("failures", 0) < 0:
        item["failures"] = 0


def load_state(path):
    try:
        state = json.loads(path.read_text())
        if not isinstance(state, dict) or state.get("version") != 2:
            return {"version": 2}
    except (OSError, ValueError):
        return {"version": 2}

    for key in ("api", "tunnel_ready", "tunnel_metadata", "public"):
        item = state.get(key)
        if item is None:
            continue
        if not isinstance(item, dict):
            state.pop(key)
        else:
            clean_entry(item)

    return state


class HealthMonitor:
    def __init__(self, state_dir, dry_run=False):
        self.state_path = state_dir / "health.json"
        self.url_path = state_dir / "public-url.txt"
        self.state = load_state(self.state_path)
        self.now = time.time()
        self.dry_run = dry_run

    def save(self):
        if not self.dry_run:
            atomic_write(self.state_path, json.dumps(self.state, indent=2) + "\n")

    def probe(self, key, url, timeout, validate):
        try:
            healthy = bool(validate(fetch_json(url, timeout)))
            detail = "valid response" if healthy else "response validation failed"
        except Exception as exc:
            healthy = False
            detail = f"{type(exc).__name__}: {exc}"

        return record(self.state, key, healthy, self.now, detail)

    def api_is_active(self):
        try:
            return (
                subprocess.run(
                    ["systemctl", "--user", "is-active", "--quiet", API_UNIT], timeout=5
                ).returncode
                == 0
            )
        except (OSError, subprocess.SubprocessError) as exc:
            report(f"api: could not inspect service: {exc}")
            return False

    def restart_api(self, item):
        report("api: local health failed for >=10 minutes; restart API only")
        if self.dry_run:
            return

        item["last_restart"] = self.now
        self.save()
        try:
            subprocess.run(
                ["systemctl", "--user", "restart", API_UNIT], check=True, timeout=60
            )
            item.update(failures=0, failed_since=self.now)
        except (OSError, subprocess.SubprocessError) as exc:
            report(f"api: restart failed: {exc}")

    def check_api(self):
        if not self.api_is_active():
            last_restart = self.state.get("api", {}).get("last_restart")
            self.state["api"] = {"last_restart": last_restart} if last_restart else {}
            return

        item = self.probe("api", API_HEALTH, 20, lambda value: value["status"] == "ok")
        if (
            not item["healthy"]
            and item["failures"] >= 10
            and self.now - item["failed_since"] >= 600
            and self.now - item.get("last_restart", 0) >= 900
        ):
            self.restart_api(item)

    def public_url(self):
        saved_url = read_text(self.url_path)
        fallback = saved_url if URL_PATTERN.fullmatch(saved_url) else None
        try:
            hostname = fetch_json(METRICS + "/quicktunnel", 5)["hostname"]
            candidate = "https://" + hostname
            if not URL_PATTERN.fullmatch(candidate):
                raise ValueError("invalid quick-tunnel hostname")
        except Exception as exc:
            detail = f"{type(exc).__name__}: {exc}; preserving saved URL"
            record(self.state, "tunnel_metadata", False, self.now, detail)
            return fallback

        record(self.state, "tunnel_metadata", True, self.now, "valid hostname")
        if candidate != saved_url:
            report(f"URL_CHANGED: {saved_url or 'unset'} -> {candidate}")
            if not self.dry_run:
                atomic_write(self.url_path, candidate + "\n")

        return candidate

    def check_tunnel(self):
        self.probe(
            "tunnel_ready",
            METRICS + "/ready",
            5,
            lambda value: value.get("readyConnections", 0) >= 1,
        )

        public_url = self.public_url()
        if public_url:
            self.probe(
                "public",
                public_url + "/health",
                15,
                lambda value: value["status"] == "ok",
            )
        else:
            record(
                self.state,
                "public",
                False,
                self.now,
                "no validated public URL available",
            )


def main():
    parser = argparse.ArgumentParser(
        description="Monitor API health and observe the public tunnel"
    )
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    DEFAULT_STATE_DIR.mkdir(parents=True, exist_ok=True)

    with (DEFAULT_STATE_DIR / "healthcheck.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("Another health check is running; skipped", flush=True)
            return

        monitor = HealthMonitor(DEFAULT_STATE_DIR, dry_run=args.dry_run)
        monitor.check_api()
        monitor.check_tunnel()
        monitor.save()


if __name__ == "__main__":
    main()
