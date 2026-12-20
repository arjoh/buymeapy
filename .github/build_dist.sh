#!/usr/bin/env bash
set -euo pipefail

poetry check --lock
poetry sync --extras tui
poetry run pytest
export SOURCE_DATE_EPOCH="$(git show -s --format=%ct HEAD)"
poetry build
poetry run twine check --strict dist/*
mkdir -p bundle/dist
cp dist/*.whl dist/*.tar.gz bundle/dist/
python .github/release_tools.py manifest

# Exercise the installed wheel, not the source tree. No live credentials.
wheel=$(realpath bundle/dist/*.whl)
smoke_dir=$(mktemp -d)
cp tests/test_client.py tests/test_aio.py tests/test_tui.py "$smoke_dir/"
(
    cd "$smoke_dir"
    python -m venv wheel-env
    wheel-env/bin/python -m pip install "buymeapy[tui] @ file://$wheel" pytest
    wheel-env/bin/python -m pip check
    wheel-env/bin/buymeapy --help
    wheel-env/bin/python -I -m pytest test_client.py test_aio.py test_tui.py
)
