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
    goals=[0.003,0.004,0.005,0.006,0.008,0.010]
    stops=[0.0055,0.0075,0.010,0.014,0.019]
    risks=[('dollar',20.0),('percent',0.02),('percent',0.01),('last_shot',0.5),('cushion',0.25)]
    holds=[60,120,240,1440]
    for stop in stops:
        for g in goals:
            for rm,rv in risks:
                for hold in holds:
                    s=copy.deepcopy(BASE); s.update(risk_mode=rm,risk_value=rv,stop=stop,goal=g,partial='half1',ladder='trail2',gate='btc_trend',hold=hold,no_rotate=True,coin_rule='learned_leader')
                    out.append((i,s)); i+=1
    return out

if __name__=='__main__':
    tasks=build(); t0=time.time(); print('tasks',len(tasks),flush=True)
    res=[]
    with mp.Pool(8) as pool:
        for item in pool.imap_unordered(task,tasks,chunksize=1):
            res.append(item)
            if len(res)%100==0: print(len(res), round(time.time()-t0,1), flush=True)
    json.dump([{'s':s,'r':r} for _,s,r in res], open('_search_leader_results.json','w'))
    god=[x for x in res if 'learned' in x[2]]
    print('ok',len(god),'elapsed',round(time.time()-t0,1))
    # learned tuning candidates: pass learned and win rate > .75
    cand=[x for x in god if x[2]['learned']['wins']>0 and x[2]['learned']['win_rate']>0.75]
    cand.sort(key=lambda x:(x[2]['learned']['best_days'] if x[2]['learned']['best_days'] is not None else 99, -x[2]['unseen']['win_rate']))
    print('learned pass wr>.75:',len(cand),'and unseen pass:',sum(1 for x in cand if x[2]['unseen']['wins']>0))
    for idx,s,r in cand[:30]:
        L,U=r['learned'],r['unseen']
        print(f"L {L['wins']}/{L['attempts']} wr={L['win_rate']:.3f} best={L['best_days']} worstW={L['worst_winning_path']} | U {U['wins']}/{U['attempts']} wr={U['win_rate']:.3f} best={U['best_days']} worstW={U['worst_winning_path']} worstA={U['worst_bal_all']} | leader={L.get('leader')} rm={s['risk_mode']}:{s['risk_value']} stop={s['stop']} goal={s['goal']} hold={s['hold']}",flush=True)
    # unseen candidates with pass and wr > .75 sorted by unseen best days
    ok=[x for x in god if x[2]['unseen']['wins']>0 and x[2]['unseen']['win_rate']>0.75]
    ok.sort(key=lambda x:(x[2]['unseen']['best_days'] if x[2]['unseen']['best_days'] is not None else 99))
    print('unseen pass wr>.75:',len(ok))
    for idx,s,r in ok[:20]:
        L,U=r['learned'],r['unseen']
        print(f"L {L['wins']}/{L['attempts']} wr={L['win_rate']:.3f} best={L['best_days']} | U {U['wins']}/{U['attempts']} wr={U['win_rate']:.3f} best={U['best_days']} worstW={U['worst_winning_path']} worstA={U['worst_bal_all']} | leader={U.get('leader')} rm={s['risk_mode']}:{s['risk_value']} stop={s['stop']} goal={s['goal']} hold={s['hold']}",flush=True)
