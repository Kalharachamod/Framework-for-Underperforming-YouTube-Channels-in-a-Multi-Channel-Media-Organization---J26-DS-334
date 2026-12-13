"""Start the local calibration server independently of a chat command session."""
import subprocess
import time
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[3]
URL = 'http://127.0.0.1:8502'
OUT = ROOT / 'research/component_2/feasibility_experiment/outputs/calibration_20261211_v1'

def healthy():
    try:
        with urlopen(URL + '/_stcore/health', timeout=2) as response:
            return response.status == 200 and response.read().strip() == b'ok'
    except OSError:
        return False

def main():
    if healthy():
        print('Annotation app is already running: ' + URL)
        return
    if not (OUT / 'batch.json').is_file():
        raise SystemExit('Calibration batch is missing. No files were changed.')
    log_path = OUT / 'server_PRIVATE.log'
    with log_path.open('ab') as log:
        process = subprocess.Popen([
            str(ROOT / '.venv/bin/python'), '-m', 'streamlit', 'run',
            str(ROOT / 'research/component_2/annotation_portal/calibration_app.py'),
            '--server.address', '127.0.0.1', '--server.port', '8502',
            '--server.headless', 'true', '--browser.gatherUsageStats', 'false',
        ], cwd=ROOT, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
           start_new_session=True, close_fds=True)
    for _ in range(30):
        if healthy():
            print('Annotation app is ready: ' + URL)
            print('Started independently of the chat command session.')
            return
        if process.poll() is not None:
            raise SystemExit('Server stopped at startup. See: ' + str(log_path))
        time.sleep(0.5)
    raise SystemExit('Server did not become ready. See: ' + str(log_path))

if __name__ == '__main__':
    main()
