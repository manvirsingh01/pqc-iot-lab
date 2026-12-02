import argparse
import datetime
import json
from pathlib import Path

def main():
    import serial
    p=argparse.ArgumentParser(description="Preserve raw serial data plus parsed JSON records")
    p.add_argument("port"); p.add_argument("output",type=Path)
    p.add_argument("--baud",type=int,default=115200)
    a=p.parse_args(); a.output.mkdir(parents=True,exist_ok=True)
    name=datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    with serial.Serial(a.port,a.baud,timeout=1) as port, (a.output/(name+".log")).open("xb") as raw, (a.output/(name+".jsonl")).open("x") as parsed:
        try:
            while True:
                line=port.read_until(b"\n",size=8192)
                if not line: continue
                raw.write(line); raw.flush()
                try: record=json.loads(line)
                except (ValueError,UnicodeError): continue
                parsed.write(json.dumps(record)+"\n"); parsed.flush()
        except KeyboardInterrupt: pass

if __name__ == "__main__": main()
