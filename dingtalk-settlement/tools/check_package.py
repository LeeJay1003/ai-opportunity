"""Read-only release file checksum validation. Does not open/create business databases."""
from pathlib import Path
import hashlib
import json
import sys

ROOT = Path(__file__).resolve().parent.parent


def main():
    manifest_path = ROOT / 'RELEASE-MANIFEST.json'
    if not manifest_path.is_file():
        print('RELEASE-MANIFEST.json not found; run this from an extracted release package.')
        return 1
    try:
        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        entries = manifest['files']
        if not isinstance(entries, dict) or not entries:
            raise ValueError('empty file list')
        failed = []
        for name, expected in entries.items():
            path = (ROOT / name).resolve()
            if not path.is_relative_to(ROOT.resolve()) or not path.is_file():
                failed.append(name)
            elif hashlib.sha256(path.read_bytes()).hexdigest() != expected:
                failed.append(name)
        if failed:
            print('Release files missing or modified:')
            for name in failed:
                print(name)
            return 1
        print(f"Release {manifest['version']}: {len(entries)} files verified. Business data and .env were not read or modified.")
        print('This checks release bytes only; complete site login, HTTPS and mobile acceptance using DEPLOYMENT-AGENT.md.')
        return 0
    except (KeyError, ValueError, TypeError, OSError) as error:
        print('Invalid release manifest: ' + type(error).__name__)
        return 1


if __name__ == '__main__':
    sys.exit(main())
