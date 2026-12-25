import copy, json, sys, time
sys.path.insert(0, '.')
import racer_learn as rl
import race_split as sp
import race_grid as rg

cfg = json.load(open('racer_config.json'))
base = cfg['active_setting']

def show(label, s):
    spd = sp.split_setting(s, '1k')
    L, U = spd['learned'], spd['unseen']
    print(f"{label:<28} L win={L['wins']:>2}/{L['attempts']:<3} wr={L['win_rate']:.3f} best={L['best_days']} "
          f"| U win={U['wins']:>2}/{U['attempts']:<3} wr={U['win_rate']:.3f} best={U['best_days']} "
          f"first_att={U['first_win_attempt']} worst_w={U['worst_winning_path']} worst_all={U['worst_bal_all']}", flush=True)
    return spd

t0=time.time()
show('base', base)
for goal in [0.005, 0.01, 0.015, 0.02, 0.03, 0.04, 0.05, 0.065, 0.08, 0.12, 0.15, None]:
    s=copy.deepcopy(base); s['goal']=goal
    show(f'goal={goal}', s)
print('elapsed', round(time.time()-t0,1))
