import sqlite3, datetime

c = sqlite3.connect('file:prints.db?mode=ro', uri=True)
cur = c.cursor()

def day_us(y, m, d):
    return int(datetime.datetime(y, m, d, tzinfo=datetime.timezone.utc).timestamp() * 1e6)

lo = day_us(2026, 9, 21)
hi = day_us(2026, 12, 1)
print('window', lo, hi)

print('--- per pair in window: days present, prints ---')
tot_days = 0
for pair, days, n in cur.execute(
    'select pair, count(distinct ts_us/86400000000), count(*) from prints '
    'where ts_us>=? and ts_us<? group by pair order by pair', (lo, hi)):
    print(pair, days, n)
    tot_days += days
print('coin-days', tot_days, 'of 910')

print('--- extents ---')
for pair, mn, mx in cur.execute(
    'select pair, min(ts_us), max(ts_us) from prints '
    'where ts_us>=? and ts_us<? group by pair order by pair', (lo, hi)):
    print(pair,
          datetime.datetime.fromtimestamp(mn / 1e6, datetime.timezone.utc).strftime('%Y-%m-%d %H:%M'),
          datetime.datetime.fromtimestamp(mx / 1e6, datetime.timezone.utc).strftime('%Y-%m-%d %H:%M'))
