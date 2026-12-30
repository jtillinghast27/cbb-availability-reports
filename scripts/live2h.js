// Live 2H check (CBB model chat, Dec 30 2026; owner: "have a message sent here whenever we have a 2H play right now").
// Run in a browser tab on api.actionnetwork.com: eval(await (await fetch(RAW+'scripts/live2h.js?cb='+Date.now())).text()); then await LIVE2H('YYYYMMDD')
// Finds D1 games at halftime (ESPN), the consensus (Action Network book 15) 1H total close and live 2H lines, the referee crew (ESPN),
// and flags the paper candidates C8 and C9. Public data only. Returns {plays, ht} ; 'ht' rows let the chat add C7 (model) itself.
var RAW = 'https://raw.githubusercontent.com/jtillinghast27/cbb-availability-reports/main/';
async function LIVE2H(D) {
  const nm = s => String(s || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[^a-z]/g, '');
  const J = u => fetch(u, { cache: 'no-store' }).then(r => r.json());
  const [M, TQ] = await Promise.all([J(RAW + 'data/ref_crew_model.json?cb=' + Date.now()), J(RAW + 'data/c9_teams.json?cb=' + Date.now())]);
  const nk = {}; Object.keys(M.refs).forEach(k => nk[nm(k)] = k);
  const sb = await J('https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/scoreboard?dates=' + D + '&groups=50&limit=300');
  const d1 = new Set((M.d1 || []).map(String));
  const ht = (sb.events || []).filter(e => { const s = e.status.type; return s.name === 'STATUS_HALFTIME' || (s.name === 'STATUS_END_PERIOD' && e.status.period === 1); });
  const an = await J('/web/v2/scoreboard/ncaab?bookIds=15&date=' + D + '&periods=firsthalf,secondhalf');
  const sent = JSON.parse(localStorage.getItem('LIVE2H_SENT') || '{}');
  const plays = [], rows = [];
  for (const e of ht) {
    const c = e.competitions[0], H = c.competitors.find(x => x.homeAway === 'home'), A = c.competitors.find(x => x.homeAway === 'away');
    if (d1.size && (!d1.has(String(H.id)) || !d1.has(String(A.id)))) continue;
    const h1h = Number(H.linescores && H.linescores[0] ? H.linescores[0].value : H.score), h1a = Number(A.linescores && A.linescores[0] ? A.linescores[0].value : A.score);
    let s = null; try { s = await J('https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/summary?event=' + e.id); } catch (x) { }
    const offs = ((s && s.gameInfo && s.gameInfo.officials) || []).map(o => o.displayName).filter(Boolean);
    const f1 = ((s && s.plays) || []).filter(p => p.period && p.period.number === 1 && /Foul/.test(p.type && p.type.text || '') && !/Technical/.test(p.type.text)).length;
    // Action Network game: match by team names
    const g = (an.games || []).find(g => { const t = {}; (g.teams || []).forEach(x => t[x.id] = nm(x.full_name)); return t[g.home_team_id] === nm(H.team.displayName) || t[g.away_team_id] === nm(A.team.displayName); });
    let h1close = null, sp2 = null, tot2 = null;
    if (g) {
      const o = (g.markets || {})['15'] || {};
      const pick = (arr, side, live) => (arr || []).find(x => x.side === side && !!x.is_live === live);
      const s2 = o.secondhalf || {}, s1 = o.firsthalf || {};
      const spH = pick(s2.spread, 'home', true) || pick(s2.spread, 'home', false), ov2 = pick(s2.total, 'over', true) || pick(s2.total, 'over', false);
      sp2 = spH ? Number(spH.value) : null; tot2 = ov2 ? Number(ov2.value) : null;     // sp2 = home 2H spread (betting sign)
      const c1 = pick(s1.total, 'over', false); h1close = c1 ? Number(c1.value) : null; // consensus pregame 1H total (close)
    }
    const rv = offs.map(r => M.refs[r] || M.refs[nk[nm(r)]]).filter(Boolean);
    const crewT2 = rv.length >= 2 ? rv.reduce((a, v) => a + v[5], 0) / rv.length : null;
    const crewF = rv.length >= 2 && rv.reduce((a, v) => a + v[6], 0) / rv.length >= 30 ? rv.reduce((a, v) => a + v[0], 0) / rv.length : null;
    const th = TQ.teams[String(H.id)], ta = TQ.teams[String(A.id)], q = TQ.q;
    const tm = th && ta && th[1] >= 30 && ta[1] >= 30 ? th[0] + ta[0] : null;
    const pts1 = h1h + h1a, d1t = h1close == null ? null : pts1 - h1close;
    const game = A.team.shortDisplayName + ' @ ' + H.team.shortDisplayName, half = A.team.shortDisplayName + ' ' + h1a + ' - ' + H.team.shortDisplayName + ' ' + h1h;
    rows.push([e.id, A.team.shortDisplayName, H.team.shortDisplayName, h1a, h1h, sp2, tot2, h1close, f1, crewT2 == null ? null : +crewT2.toFixed(2), crewF == null ? null : +crewF.toFixed(2), tm == null ? null : +tm.toFixed(2), offs.length]);
    if (tot2 == null || d1t == null) continue;
    let s9 = null; if (crewT2 != null && tm != null) { if (crewT2 >= q.cr_hi && tm >= q.tm_hi) s9 = 'OVER'; else if (crewT2 <= q.cr_lo && tm <= q.tm_lo) s9 = 'UNDER'; }
    if (s9 && ((s9 === 'OVER' && d1t <= -4) || (s9 === 'UNDER' && d1t >= 4)) && !sent[e.id + '|C9'])
      plays.push({ code: 'C9', id: e.id, game, half, play: s9 + ' ' + tot2, why: 'crew 2H tendency ' + crewT2.toFixed(2) + ' and both teams\' 2H over habit ' + tm.toFixed(1) + ' point ' + s9 + '; 1H went ' + Math.abs(d1t).toFixed(1) + ' ' + (d1t < 0 ? 'under' : 'over') + ' its 1H total (' + h1close + ')' });
    if (((crewF != null && crewF >= TQ.c8_foul_hi) || f1 >= 21) && d1t <= -4 && !sent[e.id + '|C8'])
      plays.push({ code: 'C8', id: e.id, game, half, play: 'OVER ' + tot2, why: '1H went ' + Math.abs(d1t).toFixed(1) + ' under its 1H total (' + h1close + ') with ' + ((crewF != null && crewF >= TQ.c8_foul_hi) ? 'a high-foul crew' : f1 + ' 1H fouls') });
  }
  plays.forEach(p => { sent[p.id + '|' + p.code] = Date.now(); }); localStorage.setItem('LIVE2H_SENT', JSON.stringify(sent));
  return { at: new Date().toISOString(), halftime: ht.length, plays, ht: rows };
}
