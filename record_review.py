"""Record a completed intervention for a failed quest while the worker is stopped."""
import argparse
import msvcrt
import os
from pathlib import Path
from session_state import Session


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('key',help='关卡和进度 ID，例如 1000618-1')
    parser.add_argument('stage',choices=['trained','guide'])
    parser.add_argument('note',help='已完成的培养、查到的攻略和调整')
    args=parser.parse_args()
    os.chdir(Path(__file__).resolve().parent)
    with open('grind.lock','a+b') as lock:
        msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        session=Session()
        session.status='已停止'
        session.review(args.key,args.stage,args.note)
        print(session.state['losses'][args.key])


if __name__=='__main__':
    main()
