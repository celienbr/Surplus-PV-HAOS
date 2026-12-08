"""Release admission check; uses the same comparator family as Home Assistant.
Run with awesomeversion==25.8.0 installed. Pass the real previous versions.
"""
from pathlib import Path
import re
import sys

from awesomeversion import AwesomeVersion

repo = Path(__file__).resolve().parents[1]
addon = repo / "haos_diagnostic"
version = re.search(r'^version: "([^"]+)"', (addon / 'config.yaml').read_text(), re.M)[1]
assert re.fullmatch(r'1\.0\.0-alpha\.(?:0|[1-9][0-9]*)', version), version
assert re.search(r'^ARG BUILD_VERSION=(\S+)', (addon / 'Dockerfile').read_text(), re.M)[1] == version
assert re.search(r'"version": "([^"]+)"', (addon / 'app' / 'diagnostic_server.py').read_text())[1] == version
for previous in sys.argv[1:]:
    assert AwesomeVersion(version) > AwesomeVersion(previous), (version, previous)
    print(f'{version} > {previous}: OK')
