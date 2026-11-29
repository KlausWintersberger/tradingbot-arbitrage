"""Supervise the public collector and optional authorized stream on one desktop."""
import argparse
import importlib.util
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import subprocess
import sys
import threading
import time


def forward(process,name,logger):
    with process.stdout:
        for line in process.stdout:
            logger.info("%s %s",name,line.rstrip())


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",default="nba-live.sqlite")
    parser.add_argument("--games",type=int,default=50)
    parser.add_argument("--hours",type=int,default=96)
    parser.add_argument("--stream",action="store_true")
    args=parser.parse_args()
    if min(args.games,args.hours)<1:
        parser.error("games and hours must be positive")
    if args.stream:
        needed=("KALSHI_KEY_PATH","KALSHI_KEY_ID","POLYMARKET_KEY_ID","POLYMARKET_SECRET_KEY")
        if not all(os.environ.get(k) for k in needed) or not all(importlib.util.find_spec(p) for p in ("websockets","cryptography")):
            parser.error("stream requires both authorized venue credentials and requirements-stream.txt")
    path=Path(args.db).resolve()
    commands={"REST":["collect","--games",str(args.games),"--hours",str(args.hours),"--verify","--verify-every","10"]}
    if args.stream:
        commands["stream"]=["stream"]
    handler=RotatingFileHandler(str(path)+".log",maxBytes=5_000_000,backupCount=3,encoding="utf-8")
    logging.basicConfig(level=logging.INFO,handlers=[handler,logging.StreamHandler()],format="%(asctime)s %(message)s")
    logger=logging.getLogger("supervisor")
    processes={}
    due={name:0 for name in commands}
    delay={name:1 for name in commands}
    started={}
    lock=path.with_suffix(path.suffix+".lock")
    with lock.open("a+b") as guard:
        guard.seek(0)
        if os.name=="nt":
            import msvcrt
            msvcrt.locking(guard.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
        try:
            while True:
                now=time.monotonic()
                for name,command in commands.items():
                    p=processes.get(name)
                    if p is not None and p.poll() is not None:
                        if now-started[name]>60:
                            delay[name]=1
                        logger.warning("%s exited with %s; retry in %ss",name,p.returncode,delay[name])
                        due[name]=now+delay[name]
                        delay[name]=min(60,delay[name]*2)
                        del processes[name]
                    if name not in processes and now>=due[name]:
                        p=subprocess.Popen([sys.executable,"-u",str(Path(__file__).with_name("nba.py")),"--db",str(path),*command],
                                           stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors="replace")
                        processes[name]=p
                        started[name]=now
                        threading.Thread(target=forward,args=(p,name,logger),daemon=True).start()
                        logger.info("started %s PID %d",name,p.pid)
                time.sleep(1)
        except KeyboardInterrupt:
            logger.info("stopping collection")
        finally:
            for p in processes.values():
                if p.poll() is None:
                    p.terminate()
            for p in processes.values():
                p.wait(timeout=15)


if __name__=="__main__":
    main()
