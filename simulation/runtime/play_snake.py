"""Retarget the remaining cell when a smooth certified turn can still fit."""
from simulation.runtime.snake_scene import SnakeRuntime
from simulation.scenes.play_snake import DRONES,HOME,DIRECTIONS,enter_plan,exit_plan,step_plan,retarget_plan
from simulation.scenes.trajectories import fleet_join,rest
from simulation.scenes.snake import ScenePlan

RETARGET_LEAD=.25


def build_retarget(scene,start,duration,direction,home):
    plan=retarget_plan(scene,start,duration,direction)
    if plan is None:return None
    paths,bound=fleet_join(plan.after.states(),tuple(rest(p) for p in home))
    return plan,ScenePlan(paths,None,'grid',bound)


def build(kind,start,scene,payload):
    plan=enter_plan(start) if kind=='start' else exit_plan(start) if kind=='return' else step_plan(scene,payload.get('direction'))
    exit=exit_plan(plan.after.states()) if plan.after is not None else None
    return plan,exit


class PlayerRuntime(SnakeRuntime):
    def __init__(self,server):
        super().__init__(server,DRONES,HOME,build)
        self.scene_limit=8
        self.direction=None;self.queued_scene=None
        self.program_scene=None;self.retarget_pending=None;self.responsive_turns=0
        self.max_retarget_delay=0.

    def command(self,data):
        if data.get('action')=='turn':
            direction=data.get('direction')
            if direction not in DIRECTIONS:raise ValueError('Use left, right, up or down')
            if self.return_requested or not self.program:return
            if direction==self.direction:return
            self.direction=direction
            if self.retarget_pending:
                self.retarget_pending[0].cancel();self.retarget_pending=None
            if self.pending and self.pending[2]=='step' and self.pending[1]-self.server.backend.time()>.3:
                future,when,*_=self.pending;future.cancel();self.pending=None
                self.submit('step',{},when,self.queued_scene)
            if self.program and self.program_scene is not None:
                plan,start,_=self.program
                when=self.server.backend.time()+RETARGET_LEAD
                remaining=start+plan.duration-when
                if plan.kind=='move' and remaining>=.55 and DIRECTIONS[direction]!=plan.after.heading:
                    states=self.native_states(when)
                    future=self.server.blend_worker.submit(build_retarget,self.program_scene,states,remaining,direction,self.home)
                    self.retarget_pending=(future,when,self.program,states,self.server.backend.time())
            self.emit('direction',direction=direction)
            return
        if data.get('action')=='start':
            if data.get('limit')!=8:raise ValueError('Hand-controlled Snake uses exactly eight drones')
            self.direction=None
        return super().command(data)

    def submit(self,kind,payload,when=None,scene=None):
        if kind=='step':
            self.queued_scene=scene;payload=dict(payload,direction=self.direction)
        return super().submit(kind,payload,when,scene)

    def install(self,plan,start,exit_plan):
        self.program_scene=self.scene
        if plan.kind=='grid' and not self.return_requested:
            self.return_requested=True
            self.emit('returning',reason='No clear forward path: returning to the airborne grid')
        super().install(plan,start,exit_plan)

    def update(self,now):
        if self.retarget_pending:
            future,when,source,expected,requested=self.retarget_pending
            if self.return_requested or self.program is not source:
                future.cancel();self.retarget_pending=None
            elif now+1e-8>=when:
                self.retarget_pending=None
                result=None
                if future.done() and now-when<.08:
                    try:result=future.result()
                    except Exception as error:self.emit('rejected',action='turn',reason=str(error))
                else:future.cancel()
                if result:
                    import math
                    actual=self.native_states(when)
                    error=max(math.dist(a[d],b[d]) for a,b in zip(expected,actual) for d in range(3))
                    if error<1e-5:
                        if self.pending:self.pending[0].cancel();self.pending=None
                        self.install(result[0],when,result[1])
                        self.responsive_turns+=1
                        self.max_retarget_delay=max(self.max_retarget_delay,now-requested)
                        self.emit('turning',direction=self.direction)
        super().update(now)

    def clear(self):
        if self.retarget_pending:self.retarget_pending[0].cancel()
        super().clear();self.direction=None;self.queued_scene=None
        self.retarget_pending=None;self.program_scene=None
