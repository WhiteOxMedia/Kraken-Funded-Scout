import copy, json, sys, time, multiprocessing as mp
import numpy as np
sys.path.insert(0, '.')
import race_grid_core as core
import race_grid as rg
import racer_learn as rl

ROOT='.'
cfg = json.load(open('racer_config.json'))
BASE = cfg['active_setting']
LEARN_END = 62*1440

def task(args):
    i, goal, stop = args
    D = core._init_worker()
    s=copy.deepcopy(BASE); s.update(risk_mode='dollar',risk_value=20,stop=stop,goal=goal,partial='half1',ladder='trail2',gate='btc_trend',hold=120,no_rotate=True)
    ec=rl._cfg_for_eval(s); si=ec['stop_idx']
    ent,outs=core.get_outcomes(D,ec['family'],ec['params'],'1k',ec['push_usd'],ec['goal'],ec['trail'],ec['hold'],ec['partial'],ec['partial_plan'],ec['ladder'],ec['ladder_plan'],only_si=si,timing='auto')
    out=[]
    for half,name in [((0,LEARN_END),'L'),((LEARN_END,None),'U')]:
        vals=[]
        for c in core.COINS:
            e=ent[c]; o=outs[c]
            for k in range(len(e['t'])):
                t=int(e['t'][k])
                if t<half[0] or (half[1] is not None and t>=half[1]): continue
                if not core._gate_ok(D,ent,c,k,ec['gate'],1000.0,goal,D.cost[c]): continue
                g=float(o['exit_gross'][k,si]); vals.append(g-D.cost[c])
        vals=np.array(vals)
        if len(vals):
            out.append((len(vals), float((vals>0).mean()), float(vals.mean())))
        else: out.append((0,0,0))
    return i, goal, stop, out

if __name__=='__main__':
    goals=[round(0.001+i*0.0005,4) for i in range(25)] + [0.015,0.02,0.03,0.04,0.05]
    stops=[float(x) for x in rg.STOP_GRID]
    tasks=[(i,g,s) for i,(g,s) in enumerate(( (g,s) for g in goals for s in stops ))]
    t0=time.time(); res=[]
    with mp.Pool(8) as pool:
        for item in pool.imap_unordered(task,tasks,chunksize=1): res.append(item)
    print('done',len(res),round(time.time()-t0,1),flush=True)
    json.dump([{'goal':g,'stop':s,'stats':o} for _,g,s,o in res], open('_raw_scan.json','w'))
    ok=[x for x in res if x[3][0][1]>=0.75 and x[3][0][2]>0]
    ok.sort(key=lambda x:(x[3][0][1], x[3][0][2]), reverse=True)
    print('learned wr>=.75 positive',len(ok))
    for _,g,s,o in ok[:20]:
        L,U=o
        print(f"g={g:.4f} st={s:.4f} | L n={L[0]} wr={L[1]:.3f} mean={L[2]:+.5f} | U n={U[0]} wr={U[1]:.3f} mean={U[2]:+.5f}")
    print('top learned mean among wr>=.7')
    ok2=[x for x in res if x[3][0][1]>=0.70]
    ok2.sort(key=lambda x:x[3][0][2], reverse=True)
    for _,g,s,o in ok2[:20]:
        L,U=o
        print(f"g={g:.4f} st={s:.4f} | L n={L[0]} wr={L[1]:.3f} mean={L[2]:+.5f} | U n={U[0]} wr={U[1]:.3f} mean={U[2]:+.5f}")
