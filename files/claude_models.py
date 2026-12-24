#!/usr/bin/env python3
"""Say when a watched Claude model starts working through Vertex AI.

Claude Code on Vertex AI is pinned to models the organization allows. This
reads the Vertex project and the pinned models from ~/.claude/settings.json,
sends a one-line request to each watched model that is not pinned yet, and
returns a notice for each one that answers. It never fails the run.
"""

import argparse
import json
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

PIN_KEYS = (
    "ANTHROPIC_MODEL",
    "ANTHROPIC_DEFAULT_OPUS_MODEL",
    "ANTHROPIC_DEFAULT_SONNET_MODEL",
    "ANTHROPIC_DEFAULT_HAIKU_MODEL",
)
PROJECT_RE = re.compile(r"^[a-z][a-z0-9-]{4,28}[a-z0-9]$")
REGION_RE = re.compile(r"^[a-z0-9-]+$")
MODEL_RE = re.compile(r"^[a-z0-9][a-z0-9.@-]*$")
BODY = {
    "anthropic_version": "vertex-2023-10-16",
    "max_tokens": 16,
    "messages": [{"role": "user", "content": "Reply with: ok"}],
}
# Statuses that mean the model is not available to this project yet: an
# organization policy, a missing grant, or a model Vertex does not offer.
UNAVAILABLE = {400, 403, 404}


def vertex_settings(home):
    """Project, region, and pinned models, or None when Claude Code is not on Vertex."""
    path = home / ".claude/settings.json"
    if not path.is_file():
        return None
    env = json.loads(path.read_text(encoding="utf-8")).get("env") or {}
    if str(env.get("CLAUDE_CODE_USE_VERTEX", "")).lower() not in {"1", "true", "yes"}:
        return None
    project = env.get("ANTHROPIC_VERTEX_PROJECT_ID")
    if not project:
        return None
    return {
        "project": project,
        "region": env.get("CLOUD_ML_REGION") or "global",
        "pinned": {env[key] for key in PIN_KEYS if env.get(key)},
    }


def endpoint(project, region, model):
    if not PROJECT_RE.match(project):
        raise ValueError(f"unexpected Vertex project {project!r}")
    if not REGION_RE.match(region):
        raise ValueError(f"unexpected Vertex region {region!r}")
    if not MODEL_RE.match(model):
        raise ValueError(f"unexpected model name {model!r}")
    host = "aiplatform.googleapis.com" if region == "global" else f"{region}-aiplatform.googleapis.com"
    return f"https://{host}/v1/projects/{project}/locations/{region}/publishers/anthropic/models/{model}:rawPredict"


def signed_in(home):
    credentials = home / ".config/gcloud/application_default_credentials.json"
    return shutil.which("gcloud") is not None and credentials.is_file()


def vertex_prober():
    token = subprocess.run(
        ["gcloud", "auth", "application-default", "print-access-token"],
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    ).stdout.strip()

    def probe(url):
        request = urllib.request.Request(
            url,
            data=json.dumps(BODY).encode(),
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return response.status, ""
        except urllib.error.HTTPError as error:
            try:
                message = json.loads(error.read()).get("error", {}).get("message", "")
            except (ValueError, AttributeError):
                message = ""
            return error.code, message

    return probe


def check(home, models, probe=None):
    settings = vertex_settings(home)
    if settings is None:
        return {"notices": [], "models": {}}
    watched = [model for model in models if model not in settings["pinned"]]
    if not watched:
        return {"notices": [], "models": {}}
    if probe is None:
        # Without a sign-in, the Google Cloud CLI task already says what to do.
        if not signed_in(home):
            return {"notices": [], "models": {}}
        probe = vertex_prober()

    results = {}
    notices = []
    for model in watched:
        status, message = probe(endpoint(settings["project"], settings["region"], model))
        if status == 200:
            results[model] = "works"
            notices.append(
                f"{model} now works through Vertex AI. Point the Claude Code and pi"
                " model pins at it in the private overlay, then run the bootstrap again."
            )
        elif status in UNAVAILABLE:
            results[model] = f"not available yet (HTTP {status})"
        else:
            results[model] = f"HTTP {status}"
            notices.append(f"Could not check {model} on Vertex AI: HTTP {status}. {message}".strip())
    return {"notices": notices, "models": results}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--home", required=True, type=Path)
    parser.add_argument("--models", required=True)
    args = parser.parse_args()
    try:
        result = check(args.home, json.loads(args.models))
    except Exception as exc:  # A check that only reports must not stop the run.
        result = {"notices": [f"Could not check for newer Claude models: {exc}"], "models": {}}
    json.dump(result, sys.stdout)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
