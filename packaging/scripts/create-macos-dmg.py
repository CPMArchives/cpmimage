"""Create an installable DMG from an already signed application bundle."""
from pathlib import Path
import argparse
import subprocess
import tempfile


def create(app: Path, output: Path, volume: str) -> None:
    app = app.resolve()
    if app.suffix != '.app' or not (app / 'Contents/Info.plist').is_file():
        raise ValueError('Expected a complete application bundle')
    subprocess.run(['codesign', '--verify', '--deep', '--strict', str(app)], check=True)
    output = output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='cpmimage-dmg-') as temp:
        staging = Path(temp)
        # ditto preserves signature metadata; include only the app and install target.
        subprocess.run(['ditto', '--rsrc', '--extattr', str(app), str(staging/app.name)], check=True)
        (staging/'Applications').symlink_to('/Applications')
        subprocess.run(['hdiutil', 'create', '-format', 'UDZO', '-volname', volume,
                        '-srcfolder', str(staging), str(output)], check=True)
    subprocess.run(['hdiutil', 'verify', str(output)], check=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('app', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--volume', default='CPMImage Workbench')
    args = parser.parse_args()
    create(args.app, args.output, args.volume)
