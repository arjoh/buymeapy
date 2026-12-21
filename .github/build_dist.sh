#!/usr/bin/env bash
set -euo pipefail

poetry check --lock
poetry sync --extras tui
poetry run pytest
test "$(poetry version --short)" = "${VERSION:?Expected distribution version}"
export SOURCE_DATE_EPOCH="$(git show -s --format=%ct HEAD)"
poetry build --output bundle/dist
poetry run twine check --strict bundle/dist/*
python .github/release_tools.py manifest --version "$VERSION"

# Exercise the installed wheel, not the source tree. No live credentials.
wheel=$(realpath bundle/dist/*.whl)
smoke_dir=$(mktemp -d)
cp tests/test_client.py tests/test_aio.py tests/test_tui.py "$smoke_dir/"
(
    cd "$smoke_dir"
    python -m venv wheel-env
    wheel-env/bin/python -m pip install "buymeapy[tui] @ file://$wheel" pytest
    wheel-env/bin/python -m pip check
    wheel-env/bin/python -I -c 'from importlib.metadata import version; import sys; assert version("buymeapy") == sys.argv[1]' "$VERSION"
    wheel-env/bin/buymeapy --help
    wheel-env/bin/python -I -m pytest test_client.py test_aio.py test_tui.py
)
