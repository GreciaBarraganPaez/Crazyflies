"""Status console for the hub hosted in terminal 1; no second flight controller."""
import argparse
import json
import select
import socket
import sys
import time
from simulation.core.hub_protocol import encode


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port',type=int,default=5055)
    args=parser.parse_args()
    print('Hub control runs in terminal 1. Enable webcam with E; two fists=land/menu.',flush=True)
    print('Choosing 1/2/3 starts the selected mode and takeoff; two fists ends the run.',flush=True)
    print('Keyboard fallback: x=land, menu=land/menu; q closes this console.',flush=True)
    seq=0; status=None; previous=None
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as udp:
        udp.settimeout(.25)
        try:
            while True:
                action='status'
                if sys.stdin.isatty() and select.select([sys.stdin],[],[],0)[0]:
                    key=sys.stdin.readline().strip().lower()
                    if key=='q':break
                    action={'x':'land','menu':'menu'}.get(key,'status')
                packet=dict(client='hub-console',action=action)
                if action!='status':
                    if not status:continue
                    seq+=1;packet.update(seq=seq,session=status['session'],epoch=status['epoch'])
                udp.sendto(encode(**packet),('127.0.0.1',args.port))
                try:data,_=udp.recvfrom(8192);status=json.loads(data)
                except (socket.timeout,ConnectionResetError,ValueError):time.sleep(.2);continue
                current=(status.get('mode'),status.get('phase'),status.get('state'),status.get('armed'))
                if current!=previous:print('Hub: '+str(current)+' | '+status.get('message',''),flush=True);previous=current
                time.sleep(.2)
        except KeyboardInterrupt:pass


if __name__=='__main__':main()
