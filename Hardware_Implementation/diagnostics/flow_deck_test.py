"""Read-only Flow Deck/Kalman diagnostic; sends no flight commands."""
import argparse, sys, time, csv
from pathlib import Path
from datetime import datetime
import cflib.crtp
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.log import LogConfig
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie
from cflib.crazyflie.syncLogger import SyncLogger

def main():
    p=argparse.ArgumentParser(); p.add_argument('--uri',default='radio://0/100/2M/E7E7E7E7E7'); p.add_argument('--seconds',type=float,default=15); a=p.parse_args()
    log_path=Path('Hardware_Implementation/logs')/f'flow_deck_{datetime.now():%Y%m%d_%H%M%S}.csv'; log_path.parent.mkdir(parents=True,exist_ok=True)
    cflib.crtp.init_drivers(); print(f'Connecting to {a.uri}; Flow Deck diagnostic only. Log: {log_path}')
    try:
        with SyncCrazyflie(a.uri,cf=Crazyflie(rw_cache='./cache')) as scf:
            scf.cf.param.set_value('stabilizer.estimator','2')
            cfg=LogConfig(name='FlowDeckDiagnostic',period_in_ms=200)
            for v in ('stateEstimate.x','stateEstimate.y','stateEstimate.z','range.zrange','motion.quality'): cfg.add_variable(v,'float')
            started=time.monotonic()
            with log_path.open('w',newline='',encoding='utf-8') as file, SyncLogger(scf,cfg) as logger:
                writer=csv.writer(file); writer.writerow(['time','x_m','y_m','z_m','range_mm','quality'])
                for _,data,_ in logger:
                    writer.writerow([time.time(),data['stateEstimate.x'],data['stateEstimate.y'],data['stateEstimate.z'],data['range.zrange'],data['motion.quality']]); file.flush()
                    print(f"x={data['stateEstimate.x']:+.3f} m y={data['stateEstimate.y']:+.3f} m z={data['stateEstimate.z']:+.3f} m range={data['range.zrange']:.0f} mm quality={data['motion.quality']:.0f}",flush=True)
                    if time.monotonic()-started>=a.seconds: return 0
    except Exception as e:
        print(f'Flow Deck diagnostic failed: {e}',file=sys.stderr); return 1
if __name__=='__main__': raise SystemExit(main())
