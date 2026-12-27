"""Launch the bundled UI and API on loopback."""
import argparse
from threading import Thread
from time import monotonic,sleep
from urllib.request import urlopen
import webbrowser
import uvicorn

def open_when_ready():
    deadline=monotonic()+100
    while monotonic()<deadline:
        try:
            with urlopen("http://127.0.0.1:8000/health",timeout=1) as response:
                if response.status==200:
                    webbrowser.open("http://127.0.0.1:8000/")
                    return
        except OSError:
            sleep(.5)

if __name__=="__main__":
    parser=argparse.ArgumentParser(description="Start FinGuard AI")
    parser.add_argument("--open-browser",action="store_true",help="Open the dashboard after local startup")
    args=parser.parse_args()
    if args.open_browser:Thread(target=open_when_ready,daemon=True).start()
    uvicorn.run("finguard.api:app",host="127.0.0.1",port=8000)
