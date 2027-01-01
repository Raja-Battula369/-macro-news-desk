"""Run the site on your own computer: refreshes the data, opens the page, then refreshes every 30 minutes while this window is open."""
import subprocess,sys,time,webbrowser,pathlib,os
here=pathlib.Path(__file__).resolve().parent; os.chdir(here)
try: import pandas
except ImportError:
    print('Installing pandas, one time only...'); subprocess.check_call([sys.executable,'-m','pip','install','pandas'])
opened=False
while True:
    print('Getting the latest data, about one minute...')
    ok=subprocess.run([sys.executable,'update.py','.'],env={**os.environ,'STANDALONE':'1'}).returncode==0
    print('Done.' if ok else 'The refresh failed. The page shows the last saved data.')
    if not opened: webbrowser.open((here/'index.html').as_uri()); opened=True
    if '--once' in sys.argv: break
    print('Next refresh in 30 minutes. Close this window to stop.'); time.sleep(1800)
