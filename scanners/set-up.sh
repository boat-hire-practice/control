#!/bin/bash
# The closed room and the free scanners of the arrival check, in fixed versions with fixed checksums. Anything else stops the check.
set -euo pipefail
docker pull --quiet "$(python3 -c 'import json; print(json.load(open("config.json"))["image"])')"
to="$1"; here="$(cd "$(dirname "$0")" && pwd)"; mkdir -p "$to/bin"; cd "$to"
get() { curl --fail --silent --show-error --location --proto '=https' --output "$3" "https://github.com/$1/releases/download/$2/$4"; echo "$5  $3" | sha256sum --check --quiet; }
get gitleaks/gitleaks v8.30.1 gitleaks.tar.gz gitleaks_8.30.1_linux_x64.tar.gz 551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb
get google/osv-scanner v2.7.0 bin/osv-scanner osv-scanner_linux_amd64 160c6253e2922e9e0a6a9771c5c4c40a4b3c6090b34a3cdd5e80c96cc2e4218b
tar -xzf gitleaks.tar.gz -C bin gitleaks; rm gitleaks.tar.gz; chmod 755 bin/*
# semgrep's public rules for Python from one fixed commit (14 December 2026), never from the server at every check. Only the rules, not their examples.
RULES="bcee624f7732fd29d7fea9a3256a4aa9d3a9bbe3"; RULES_SUM="608db49226f57d2dc3ac0cf31ddfe1f1c7f45a2f42cf109388d8c8a6d6466ac4"
curl --fail --silent --show-error --location --proto '=https' --output rules.tar.gz "https://github.com/semgrep/semgrep-rules/archive/$RULES.tar.gz"
echo "$RULES_SUM  rules.tar.gz" | sha256sum --check --quiet
mkdir rules; tar -xzf rules.tar.gz -C rules --strip-components=2 "semgrep-rules-$RULES/python"; rm rules.tar.gz; find rules -type f ! -name "*.yaml" -delete; test -n "$(find rules -name "*.yaml" -print -quit)"
python3 -m venv python; python/bin/pip install --quiet --disable-pip-version-check --only-binary :all: --require-hashes --requirement "$here/requirements.txt"
