"""Exercise the new macro's sampled pupil and per-pixel solver with analytic ray functions."""
from pathlib import Path
import math
import re

path = Path(__file__).resolve().parent/'normalized_ret'/'OffnerPixelTrace_UTF8.txt'
macro = path.read_text(encoding='utf-8')
assert path.with_suffix('.ZPL').with_name('OffnerPixelTrace.ZPL').read_text(encoding='utf-16') == macro

def compile_block(block):
    level = 0
    lines = []
    for raw in block.splitlines():
        line = raw.strip()
        if not line or line.startswith('!'):
            continue
        line = line.replace('&', ' and ').replace('|', ' or ')
        if line in ['ENDIF', 'NEXT']:
            level -= 1
            continue
        if line == 'ELSE':
            lines.append('    '*(level-1)+'else:')
        elif line.startswith('IF '):
            lines.append('    '*level+'if '+line[3:]+':')
            level += 1
        elif line.startswith('FOR '):
            name, start, end, increment = (x.strip() for x in line[4:].split(','))
            lines.append('    '*level+f'for {name} in range(int({start}), int({end})+1, int({increment})):')
            level += 1
        elif line.startswith('RAYTRACE '):
            lines.append('    '*level+'trace('+line[9:]+')')
        elif line.startswith('PRINT jobid,'):
            pass
        else:
            lines.append('    '*level+line)
    assert level == 0
    return compile('\n'.join(lines), str(path), 'exec')

bounds = compile_block(macro[macro.index('naz = 360'):macro.index('IF ((azfit < 4)')])
start = macro.index('    axisu = midu')
solver = compile_block(macro[start:macro.index('    PRINT jobid', start)])
class Rays:
    def __init__(self, nonlinear=False, obscuration=0):
        self.nonlinear = nonlinear
        self.obscuration = obscuration
        self.px = self.py = 0
    def trace(self, hx, hy, px, py, wave):
        self.px, self.py = px, py
    def error(self):
        return int(math.hypot(self.px, self.py) > 1 + 1e-12)
    def vignette(self):
        return int(math.hypot(self.px, self.py) < self.obscuration)
    def xy(self, surface):
        if surface == 6:
            return -350*self.px, -350*self.py
        beta = .2 if self.nonlinear else 0
        return 3+25*(self.px-beta*self.px**3), -2+15*(self.py-beta*self.py**3)

def run(cutrad, nx, ny, *, rotated=False, nonlinear=False, obscuration=0):
    rays = Rays(nonlinear, obscuration)
    env = dict(schema=3, trace=rays.trace, SQRT=math.sqrt, ABSO=abs, ACOS=math.acos,
               COSI=math.cos, SINE=math.sin, RAYE=rays.error, RAYV=rays.vignette,
               RAYX=lambda surf: rays.xy(surf)[0], RAYY=lambda surf:rays.xy(surf)[1],
               hx=0, hy=0, wave=1, sut=6, ret=11, factor=1, mcx=0, mcy=0,
               cutrad=cutrad, rotc=int(not rotated), rots=int(rotated), flipx=1, flipy=-1,
               normx=nx, normy=ny, tol=1e-7, maxit=20, dh=1e-5,
               seedok=(0 if obscuration else 5), seedx=3, seedy=-2,
               a11=25, a12=0, a21=0, a22=15, seeddet=375)
    exec(bounds,env)
    env.update(midu=(env['bminu']+env['bmaxu'])/2,midv=(env['bminv']+env['bmaxv'])/2)
    exec(solver,env)
    return env

p=run(0,.3,.4,rotated=True)
assert p['azfit']==360 and p['ok']==1
assert abs(p['mx']+140)<1e-7 and abs(p['my']+105)<1e-7
assert abs(p['targetu']-13)<1e-12 and abs(p['targetv']-2.5)<1e-12
p=run(340,.5,0,nonlinear=True)
edge=340/350
expected=3+12.5*(edge-.2*edge**3)
assert p['ok']==1 and abs(p['targetu']-expected)<1e-7
assert abs(p['mx']+170)>3 and p['residual']<1e-7
p=run(0,1,1)
assert p['ok']==0
p=run(0,.6,0,obscuration=.2)
assert p['ok']==1 and abs(p['mx']+210)<1e-6

stack=[]
for line in macro.splitlines():
    s=line.strip()
    if s.startswith('IF '):stack.append('IF')
    if s.startswith('FOR '):stack.append('FOR')
    if s=='ENDIF':assert stack.pop()=='IF'
    if s=='NEXT':assert stack.pop()=='FOR'
    assert all(len(t)<360 for t in re.findall(r'"([^"]*)"',s))
assert not stack
reads=[line.strip()[5:].split(',') for line in macro.splitlines() if line.strip().startswith('READ ')]
assert list(map(len,reads))==[22,5,7]
forward=macro[macro.index('FOR item, 1, count, 1'):macro.index('PRINT "正向网格追迹完成')]
assert forward.count('RAYTRACE ')==1 and forward.count('FOR ')==1
print('PASS: current-model bounds, 680 mm clipping, rotated axes, nonlinear hits, obscured center and unreachable targets (analytic fixtures)')

