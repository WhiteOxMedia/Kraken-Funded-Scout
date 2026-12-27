import copy, json, sys, time, multiprocessing as mp
sys.path.insert(0, '.')
import race_split as sp

cfg = json.load(open('racer_config.json'))
BASE = cfg['active_setting']

def task(args):
    idx, s = args
    try:
        return idx, s, sp.split_setting(s, '1k')
    except Exception as e:
        return idx, s, {'error': f'{type(e).__name__}: {e}'}

def build():
    out=[]; i=0
    goals=[0.001,0.0015,0.002,0.003,0.004,0.005,0.006,0.008,0.010,0.015,0.020]
    stops=[0.0028,0.0040,0.0055,0.0075,0.0100,0.0140,0.0190,0.0260]
    for stop in stops:
        for g in goals:
            s=copy.deepcopy(BASE); s.update(risk_mode='percent',risk_value=0.005,stop=stop,goal=g,partial='none',ladder='none',gate='btc_trend',hold=120,no_rotate=True)
            out.append((i,s)); i+=1
    return out

if __name__=='__main__':
    tasks=build(); t0=time.time(); print('tasks',len(tasks),flush=True)
    res=[]
    with mp.Pool(8) as pool:
        for item in pool.imap_unordered(task,tasks,chunksize=1):
            res.append(item)
    json.dump([{'s':s,'r':r} for _,s,r in res], open('_explore4_results.json','w'))
    good=[x for x in res if 'unseen' in x[2] and x[2]['unseen']['wins']>0]
    good.sort(key=lambda x: (x[2]['unseen']['win_rate'], -(x[2]['unseen']['best_days'] or 99), x[2]['unseen']['wins']), reverse=True)
    print('unseen winners',len(good),'elapsed',round(time.time()-t0,1))
    for idx,s,r in good[:25]:
        L,U=r['learned'],r['unseen']
        print(f"stop={s['stop']} goal={s['goal']} | L {L['wins']}/{L['attempts']} wr={L['win_rate']:.3f} best={L['best_days']} | U {U['wins']}/{U['attempts']} wr={U['win_rate']:.3f} best={U['best_days']} worstW={U['worst_winning_path']} worstA={U['worst_bal_all']} trades={U['trades']}", flush=True)
    allres=[x for x in res if 'unseen' in x[2]]
    allres.sort(key=lambda x: (x[2]['unseen']['win_rate'], x[2]['unseen']['wins']), reverse=True)
    print('top winrate unseen:')
    for idx,s,r in allres[:10]:
        L,U=r['learned'],r['unseen']
        print(f"stop={s['stop']} goal={s['goal']} | L {L['wins']}/{L['attempts']} wr={L['win_rate']:.3f} | U {U['wins']}/{U['attempts']} wr={U['win_rate']:.3f} trades={U['trades']} worst={U['worst_bal_all']}", flush=True)
