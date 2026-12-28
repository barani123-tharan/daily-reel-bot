#!/usr/bin/env python3
"""Pinned local-only HyperFrames command launcher; no account or cloud commands."""
import os
import shutil
import subprocess
import sys

VERSION = "0.10.80"
ALLOWED = {"--version", "--help", "init", "lint", "check", "snapshot", "render", "doctor", "info", "compositions", "timeline", "preview", "telemetry"}
BLOCKED_FLAGS = {"--cloud", "--docker", "--lambda", "--cloudrun", "--share", "--publish", "--open", "--remote-debugging-port", "--user-data-dir", "--provider", "--skill", "--example", "--audio", "--video"}

def main():
    args = sys.argv[1:]
    if not args or args[0] not in ALLOWED:
        raise SystemExit("Only explicitly supported local HyperFrames commands are permitted.")
    if args[0] == "telemetry" and args[1:] not in (["status", "--json"], ["status"]):
        raise SystemExit("Only telemetry status is permitted; the wrapper always opts out.")
    if args[0] == "timeline" and any(a in {"move","trim","split","set","duplicate","delete","apply","undo","ids"} for a in args[1:]):
        raise SystemExit("This wrapper permits read-only timeline inspection.")
    if any(a.split("=", 1)[0] in BLOCKED_FLAGS for a in args[1:]):
        raise SystemExit("Flag not allowed in the local-only wrapper.")
    if args[0] == "init":
        for flag in ("--skip-skills", "--non-interactive"):
            if flag not in args:
                args.append(flag)
    if args[0] == "preview" and "--stop" not in args and "--no-open" not in args:
        args.append("--no-open")
    env = {k: v for k, v in os.environ.items() if k in {
        "PATH","HOME","USER","LOGNAME","SHELL","TMPDIR","TEMP","TMP","LANG","LC_ALL","SYSTEMROOT","WINDIR","APPDATA","LOCALAPPDATA","XDG_CACHE_HOME","XDG_CONFIG_HOME","DISPLAY","WAYLAND_DISPLAY","PUPPETEER_EXECUTABLE_PATH","CHROME_PATH","HTTP_PROXY","HTTPS_PROXY","NO_PROXY","http_proxy","https_proxy","no_proxy","SSL_CERT_FILE","SSL_CERT_DIR","NODE_EXTRA_CA_CERTS","NPM_CONFIG_REGISTRY","npm_config_registry"
    }}
    env.update({"HYPERFRAMES_NO_TELEMETRY":"1","DO_NOT_TRACK":"1",
                "HYPERFRAMES_SKIP_SKILLS":"1","HYPERFRAMES_NO_UPDATE_CHECK":"1"})
    # Prefer HyperFrames' pinned browser; only use an explicitly configured binary.
    browser = os.environ.get("HYPERFRAMES_BROWSER_PATH")
    if browser:
        if not os.path.isabs(browser) or not os.access(browser, os.X_OK):
            raise SystemExit("Configured HYPERFRAMES_BROWSER_PATH is not executable.")
        env["HYPERFRAMES_BROWSER_PATH"] = browser
    npx = shutil.which("npx") or shutil.which("npx.cmd")
    if not npx:
        raise SystemExit("Node.js/npm npx is required.")
    return subprocess.call([npx, "--yes", "hyperframes@" + VERSION, *args], env=env)

if __name__ == "__main__":
    sys.exit(main())
