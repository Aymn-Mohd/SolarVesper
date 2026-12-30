"""CPU flight energy library on the 40-row mission geometry, one sortie per row."""
import sys,os,json
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from vesper.study import world
ROOT=Path.home()/'Desktop/SolarLab-72h'
DRONE=ROOT/'SolarLab-drone'
sys.path.insert(0,str(DRONE))
from maps.config_schema import load_config
from maps.drone.flight import Drone
from maps.drone.world import from_farm
cfg=load_config(str(DRONE/'configs/solarlab_drone.yaml'))
w=world(9300,40,365,10)
park=from_farm(9300,w.base)
def fly(row):
    d=Drone(cfg.robot,park,seed=100+row)
    y=w.panels[f'r{row:03}_p000'][1]
    x0,x1=park.lo[:,0].min(),park.hi[:,0].max()
    z=d.safe_altitude
    d.arm()
    d.start_mission([(x0,y,z),(x1,y,z),'rtl'])
    while d.armed and not d.crashed and d.t<600:
        d.step()
        d.events.clear()
    return dict(row=row,altitude=z,seconds=d.t,wh=cfg.robot.power.battery_wh-d.battery_wh,
                ok=bool(d.landed and not d.crashed and not d.armed and d.mission_index>=2),
                end=d.mission_index,crash=d.crashed)
if __name__=='__main__':
    print(park.pad_xy,park.top,flush=True)
    with ProcessPoolExecutor(8) as pool:
        for result in pool.map(fly,range(1,41)):
            print(json.dumps(result),flush=True)
