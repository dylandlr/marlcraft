"""Low-priority segmented footage capture from the external spectator."""
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import time
import uuid
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent / 'training' / 'footage'
OWNER = 'recorder-' + str(uuid.uuid4())
CAMERA = 'http://127.0.0.1:3000/'
LEASE = 'http://127.0.0.1:4173/api/camera'
TARGETS = ('Gpt', 'Gemini', 'Claude')
INTERVAL_SECONDS = 300


def lease(target):
    request = Request(LEASE, json.dumps({'target': target, 'owner': OWNER}).encode(),
                      {'X-Dashboard-Camera': '1', 'Content-Type': 'application/json'})
    try:
        with urlopen(request, timeout=2) as response:
            return response.status
    except HTTPError as error:
        return error.code
    except (URLError, TimeoutError):
        return 503


def record(browser, target):
    if sum(file.stat().st_size for file in ROOT.glob('*.webm')) >= 3 * 1024**3:
        return
    if shutil.disk_usage(ROOT).free < 3 * 1024**3 or lease(target) not in (202, 204):
        return
    try:
        for _ in range(8):
            status = lease(target)
            if status == 204:
                break
            if status != 202:
                return
            time.sleep(1)
        else:
            return
        start = datetime.now(timezone.utc)
        context = browser.new_context(viewport={'width': 640, 'height': 360},
                                      record_video_dir=str(ROOT / '.partial'),
                                      record_video_size={'width': 640, 'height': 360})
        video = None
        completed = False
        try:
            page = context.new_page()
            video = page.video
            page.goto(CAMERA + '?perspective=third', timeout=10000, wait_until='domcontentloaded')
            page.locator('canvas').wait_for(timeout=10000)
            for _ in range(4):
                if lease(target) != 204:
                    return
                page.wait_for_timeout(5000)
            completed = lease(target) == 204
        finally:
            context.close()
            if video:
                try:
                    if completed:
                        name = f'{start:%Y%m%dT%H%M%S}-{target}.webm'
                        video.save_as(ROOT / name)
                        metadata = (ROOT / name).with_suffix('.json')
                        staged = metadata.with_suffix('.tmp')
                        staged.write_text(json.dumps({
                            'agent': target, 'source': 'external spectator', 'perspective': 'third',
                            'started_at': start.isoformat(), 'ended_at': datetime.now(timezone.utc).isoformat(),
                            'media': name,
                        }))
                        staged.replace(metadata)
                finally:
                    video.delete()
    finally:
        lease(None)


if __name__ == '__main__':
    with sync_playwright() as p:
        browser = p.chromium.launch(args=['--use-angle=swiftshader', '--enable-unsafe-swiftshader'])
        index = 0
        while True:
            try:
                record(browser, TARGETS[index % len(TARGETS)])
            except Exception as error:
                print('Capture failed:', type(error).__name__, flush=True)
            index += 1
            time.sleep(INTERVAL_SECONDS)
