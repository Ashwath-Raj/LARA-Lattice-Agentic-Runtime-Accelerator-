#!/usr/bin/env sh
# Regenerate each independent profile from the repository root.
set -eu
cd "$(dirname "$0")/.."
compile_profile() {
    uv pip compile --universal --python-version 3.12 --no-header "$@"
}
compile_profile requirements.in -o requirements.txt
compile_profile -c requirements.txt requirements-portable.in -o requirements-portable.txt
compile_profile -c requirements.txt -c requirements-portable.txt requirements-google.in -o requirements-google.txt
compile_profile requirements-dev.in -o requirements-dev.txt
