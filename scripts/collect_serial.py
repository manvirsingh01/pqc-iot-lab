import argparse
import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.run_storage import BOARDS, PROFILES, new_run, export_run

def main():
    import serial
    p=argparse.ArgumentParser(description="Preserve raw serial data plus parsed JSON records")
    p.add_argument("port"); p.add_argument("output",type=Path)
    p.add_argument("--baud",type=int,default=115200)
    p.add_argument("--board", choices=BOARDS[:-1], default="esp32")
    p.add_argument("--profile", choices=PROFILES, default="offline")
    a=p.parse_args()
    directory = new_run("hw", a.board, a.profile, a.output)
    with serial.Serial(a.port,a.baud,timeout=1) as port, (directory/"serial.log").open("xb") as raw, (directory/"records.jsonl").open("x") as parsed:
        try:
            while True:
                line=port.read_until(b"\n",size=8192)
                if not line: continue
                raw.write(line); raw.flush()
                try: record=json.loads(line)
                except (ValueError,UnicodeError): continue
                if not isinstance(record, dict): continue
                parsed.write(json.dumps(record)+"\n"); parsed.flush()
        except KeyboardInterrupt: pass
        finally:
            parsed.flush()
            export_run(directory)

if __name__ == "__main__": main()
