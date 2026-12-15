import sys
sys.path.insert(0,'../../tools'); sys.path.insert(0,'.')
import outread, harness
case, el, a, b = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
d='/home/claude/work/h1/'+case
cs=harness.CASES[case]
printed=[c['id'] for c in cs['conds']][:6]+[[n for n in cs['nodes'] if n not in {c['up'] for c in cs['conds']}][0]]
ref,_=harness.read_swmm4(d+'/s4.txt',printed)
o=outread.read(d+'/transport.out'); k=outread.read(d+'/kinwave.out')
def g(o,e): return o['link'](o['links'].index(e),0) if e in o['links'] else o['node'](o['nodes'].index(e),4)
q=g(o,el); qk=g(k,el)
src=list(cs['inflows'].values())[0]
for i in range(a,b):
    print(i+1, '%8.3f %8.3f %8.3f   in %7.3f'%(ref[el][i], q[i], qk[i], harness.interp(src,(i+1)/60)))
