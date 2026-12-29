"""Export the referee crew model (Dec 24 study, ref_live.py) for the Apps Script crew alert (Scheduler v9.68, owner Dec 28 9:54 PM).
Public referee / team stats only: each referee's shrunk game tendencies (earlier games only), the crew-model coefficients, team FT-rate
habits (season to date) and the D1 team ids.
  python3 export_model.py [STATE_PKL] [BEFORE_DATE] > ref_crew_model.json"""
import sys, json, pickle, datetime, numpy as np, pandas as pd
H = '/home/claude/h2'; K = 25.0
SF = sys.argv[1] if len(sys.argv) > 1 else f'{H}/out/crew_state.pkl'
D = sys.argv[2] if len(sys.argv) > 2 else (datetime.datetime.now(datetime.UTC).replace(tzinfo=None) - datetime.timedelta(hours=7)).strftime('%Y-%m-%d')
st = pickle.load(open(SF, 'rb'))
# feature order for the coefficients: X0 = cr_fouls_r, cr_fta_r, cr_pace_r, cr_tot_res, cr_f21_r, cr_t2_res, team_ftr_idx
IDX = [0, 1, 2, 3, 5, 6]          # positions in the 7 running sums (fouls, fta, pace, tot, hfd, f21, t2)
refs = {}
for r, v in st['acc'].items():
    v = np.array(v); n = v[-1]
    refs[r] = [round(float(v[i] / (n + K)), 5) for i in IDX] + [int(n)]
d1 = sorted(map(int, json.load(open('/tmp/wt-main/scripts/model_live_dec12_d1_team_ids.json'))))
TB = pd.read_csv('/home/claude/data/raw/team_box_2027.csv', usecols=['game_id', 'game_date', 'team_id', 'field_goals_attempted', 'free_throws_attempted'], low_memory=False)
TB = TB[TB.game_date < D].copy()
for c in ('field_goals_attempted', 'free_throws_attempted'): TB[c] = pd.to_numeric(TB[c], errors='coerce')
TB['ftr'] = TB.free_throws_attempted / TB.field_goals_attempted
s1 = set(d1)
opp = TB[['game_id', 'team_id', 'ftr']].merge(TB[['game_id', 'team_id', 'ftr']], on='game_id', suffixes=('', '_o'))
opp = opp[(opp.team_id != opp.team_id_o) & opp.team_id.isin(s1) & opp.team_id_o.isin(s1)]
TF = opp.groupby('team_id').agg(ftrf=('ftr', 'mean'), ftra=('ftr_o', 'mean'), n=('ftr', 'size'))
g1 = TB[TB.game_id.isin(opp.game_id)]; LG = float(g1.free_throws_attempted.sum() / g1.field_goals_attempted.sum())
teams = {str(int(t)): [round(float(r.ftrf), 5), round(float(r.ftra), 5), int(r.n)] for t, r in TF.iterrows() if pd.notna(r.ftrf) and pd.notna(r.ftra)}
out = dict(v=1, built=datetime.datetime.now(datetime.UTC).replace(tzinfo=None).strftime('%Y-%m-%dT%H:%MZ'), state_last_date=st['last_date'], team_box_before=D,
           note='Referee crew model (CBB model chat, Dec 24 2026 study). refs: [fouls, fta, pace, total_vs_close, 2H-1H fouls, 2H_total_vs_implied, games]; shrunk K=25. pred = coef . [1, crew means (6), team_ftr_idx]; team_ftr_idx = ((h_ftrf+a_ftra)/2 + (a_ftrf+h_ftra)/2)/2 - lg. Needs crew mean games >= 30 and both teams 5+ D1 games.',
           K=K, coef_fg=[round(x, 6) for x in st['coef']['y_fg']], coef_1h=[round(x, 6) for x in st['coef']['y_1h']], lg=round(LG, 6), d1=d1, teams=teams, refs=refs)
json.dump(out, sys.stdout, separators=(',', ':'))
