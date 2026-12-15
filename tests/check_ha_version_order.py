"""Admission: compare against the actual public main using Home Assistant's comparator.

Requires awesomeversion==25.8.0 and read access to GitHub. Failure to read or
validate the public reference is an admission failure, never a skipped check.
"""
import argparse
import json
from pathlib import Path
import re
import sys
from urllib.request import Request, urlopen

from awesomeversion import AwesomeVersion

API = 'https://api.github.com/repos/celienbr/Surplus-PV-HAOS/commits/main'
RAW = 'https://raw.githubusercontent.com/celienbr/Surplus-PV-HAOS/{}/haos_diagnostic/config.yaml'
ALPHA = r'1\.0\.0-alpha\.(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*))?'


# Preserve legacy identifiers for comparison. New releases can also use
# three numeric components without leading zeros.
STABLE = r'(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}'
PATTERN = rf'(?:{ALPHA}|{STABLE})'
CANDIDATE = rf'(?:1\.0\.0-alpha\.(?:0|[1-9][0-9]*)|{STABLE})'


def config_version(content):
    found = re.findall(r'^version: "([^"]+)"\s*$', content, re.M)
    if len(found) != 1 or not re.fullmatch(PATTERN, found[0]):
        raise ValueError('Version de référence absente ou invalide')
    return found[0]


def fetch(url):
    request = Request(url, headers={'User-Agent': 'Surplus-PV-release-check', 'Accept': 'application/vnd.github+json'})
    with urlopen(request, timeout=15) as response:
        return response.read().decode('utf-8')


def public_reference():
    sha = json.loads(fetch(API)).get('sha')
    if not isinstance(sha, str) or not re.fullmatch('[0-9a-f]{40}', sha):
        raise ValueError('Commit de référence public absent ou invalide')
    return sha, config_version(fetch(RAW.format(sha)))


def admit(candidate, previous):
    if not isinstance(previous, str) or not re.fullmatch(PATTERN, previous):
        raise ValueError('Version précédente absente ou invalide')
    if not isinstance(candidate, str) or not re.fullmatch(PATTERN, candidate):
        raise ValueError('Version candidate invalide')
    if not AwesomeVersion(candidate) > AwesomeVersion(previous):
        raise ValueError(f'{candidate} ne dépasse pas {previous} selon Home Assistant')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--installed-version', help='version supplémentaire effectivement installée, si connue')
    args = parser.parse_args()
    addon = Path(__file__).resolve().parents[1] / 'haos_diagnostic'
    version = config_version((addon / 'config.yaml').read_text())
    if not re.fullmatch(CANDIDATE, version):
        raise ValueError('Version candidate non admissible')
    docker = re.search(r'^ARG BUILD_VERSION=(\S+)', (addon / 'Dockerfile').read_text(), re.M)
    api = re.search(r'"version": "([^"]+)"', (addon / 'app' / 'diagnostic_server.py').read_text())
    if not docker or not api or docker[1] != version or api[1] != version:
        raise ValueError('Versions config, Docker et API incohérentes')
    sha, previous = public_reference()
    admit(version, previous)
    print(f'Public main {sha}: {version} > {previous}: OK')
    if args.installed_version is not None:
        admit(version, args.installed_version)
        print(f'Installation déclarée: {version} > {args.installed_version}: OK')


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        print(f'Admission impossible : {error}', file=sys.stderr)
        sys.exit(1)
