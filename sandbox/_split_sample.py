import json, sys, time, multiprocessing as mp
sys.path.insert(0,'.')
import race_grid_core as core
import race_split as sp

def task(row):
    try:
        cfg=core.decode_row(row)
        setting={k:cfg.get(k) for k in ('family','params','push_usd','goal','stop','trail','hold','partial','ladder','risk_mode','risk_value','gate','floor_lock')}
        r=sp.split_setting(setting,'1k')
        return row,setting,r
    except Exception as e:
        return row,None,{'error':f'{type(e).__name__}: {e}'}

if __name__=='__main__':
    n=int(sys.argv[1]) if len(sys.argv)>1 else 300
    rows=core.sample_rows(n, seed=20261215, start=0)
    t0=time.time(); out=[]
    print('rows',len(rows),flush=True)
    with mp.Pool(8) as pool:
        for i,item in enumerate(pool.imap_unordered(task,rows,chunksize=1)):
            out.append(item)
            if (i+1)%50==0: print(i+1, round(time.time()-t0,1), flush=True)
    json.dump([{'row':r,'setting':s,'r':x} for r,s,x in out], open('_split_sample_results.json','w'))
    good=[x for x in out if x[2] and 'unseen' in x[2] and x[2]['unseen']['wins']>0]
    good.sort(key=lambda x:(x[2]['unseen']['win_rate'], -(x[2]['unseen']['best_days'] or 99), x[2]['unseen']['wins']), reverse=True)
    print('done',len(out),'unseen winners',len(good),'elapsed',round(time.time()-t0,1))
    for row,s,r in good[:20]:
        L,U=r['learned'],r['unseen']
        print(f"row={row} fam={s['family']} p={s['params']} gate={s['gate']} goal={s['goal']} stop={s['stop']} hold={s['hold']} risk={s['risk_mode']}:{s['risk_value']} part={s['partial']} lad={s['ladder']} | L {L['wins']}/{L['attempts']} wr={L['win_rate']:.3f} best={L['best_days']} | U {U['wins']}/{U['attempts']} wr={U['win_rate']:.3f} best={U['best_days']} worstW={U['worst_winning_path']} worstA={U['worst_bal_all']}",flush=True)
