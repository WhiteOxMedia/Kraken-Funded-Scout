import copy, json, sys, time, multiprocessing as mp
sys.path.insert(0, '.')
import race_split as sp
import race_grid_core as core
import racer_learn as rl

cfg = json.load(open('racer_config.json'))
BASE = cfg['active_setting']

def task(args):
    idx, s = args
    try:
        spd = sp.split_setting(s, '1k')
        return idx, s, spd
    except Exception as e:
        return idx, s, {'error': f'{type(e).__name__}: {e}'}

def build():
    out=[]; i=0
    goals=[0.01,0.02,0.03,0.04,0.05,0.065,0.08,0.1,0.12]
    for rv in [0.10,0.15,0.25,0.40]:
        for g in goals:
            s=copy.deepcopy(BASE); s['risk_mode']='cushion'; s['risk_value']=rv; s['goal']=g
            out.append((i,s)); i+=1
    for rv in [2.5,5.0,7.5,10.0,15.0]:
        for stop in [0.0028,0.0040]:
            for g in goals:
                s=copy.deepcopy(BASE); s['risk_mode']='dollar'; s['risk_value']=rv; s['stop']=stop; s['goal']=g
                out.append((i,s)); i+=1
    for rv in [0.0025,0.005,0.010]:
        for stop in [0.0028,0.0040]:
            for g in goals:
                s=copy.deepcopy(BASE); s['risk_mode']='percent'; s['risk_value']=rv; s['stop']=stop; s['goal']=g
                out.append((i,s)); i+=1
    for g in goals:
        s=copy.deepcopy(BASE); s['risk_mode']='last_shot'; s['risk_value']=0.5; s['goal']=g
        out.append((i,s)); i+=1
    return out

if __name__=='__main__':
    tasks=build(); t0=time.time(); print('tasks',len(tasks),flush=True)
    res=[]
    with mp.Pool(8) as pool:
        for item in pool.imap_unordered(task,tasks,chunksize=1):
            res.append(item)
            if len(res)%50==0: print(len(res), round(time.time()-t0,1), flush=True)
    json.dump([{'s':s,'r':r} for _,s,r in res], open('_explore_results.json','w'))
    good=[x for x in res if 'unseen' in x[2] and x[2]['unseen']['wins']>0]
    good.sort(key=lambda x: (x[2]['unseen']['win_rate'], -(x[2]['unseen']['best_days'] or 99), x[2]['unseen']['wins']), reverse=True)
    print('unseen winners',len(good),'elapsed',round(time.time()-t0,1))
    for idx,s,r in good[:30]:
        L,U=r['learned'],r['unseen']
        print(f"{s['risk_mode']} {s['risk_value']} stop={s['stop']} goal={s['goal']} | L {L['wins']}/{L['attempts']} wr={L['win_rate']:.3f} best={L['best_days']} | U {U['wins']}/{U['attempts']} wr={U['win_rate']:.3f} best={U['best_days']} worstW={U['worst_winning_path']} worstA={U['worst_bal_all']} trades={U['trades']}", flush=True)
    # also top learned
    allok=[x for x in res if 'learned' in x[2]]
    allok.sort(key=lambda x: (x[2]['learned']['wins'], x[2]['learned']['win_rate']), reverse=True)
    print('top learned:')
    for idx,s,r in allok[:10]:
        L,U=r['learned'],r['unseen']
        print(f"{s['risk_mode']} {s['risk_value']} stop={s['stop']} goal={s['goal']} | L {L['wins']}/{L['attempts']} wr={L['win_rate']:.3f} best={L['best_days']} | U {U['wins']}/{U['attempts']} wr={U['win_rate']:.3f}", flush=True)
