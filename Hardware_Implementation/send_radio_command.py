import argparse, json, socket
p=argparse.ArgumentParser(); p.add_argument('type',choices=['enable','takeoff','land','emergency']); p.add_argument('--host',default='127.0.0.1'); p.add_argument('--port',type=int,default=5060); p.add_argument('--value',type=lambda x:x.lower()=='true',default=True); a=p.parse_args(); packet={'type':a.type}
if a.type=='enable': packet['value']=a.value
socket.socket(socket.AF_INET,socket.SOCK_DGRAM).sendto(json.dumps(packet).encode(),(a.host,a.port))
