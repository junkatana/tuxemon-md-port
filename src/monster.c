// Monsters: statistics, experience, techniques, evolution and the party.
#include "game.h"

Mon foe[PARTY];

u32 exp_for(u16 l) { return (u32)(l * l) * l; }

void mon_stats(Mon *m)
{
	const MonDef *d = &mon_table[m->id];
	for (u16 i = 0; i < N_STATS; i++)
	{
		u16 v = d->shape[i] * (m->level + 7) + m->iv[i] + (u16)m->tp[i] * m->level / 100, p = 10;
		if (taste_stat[m->taste_cold] == i) p = 9;
		if (taste_stat[6 + m->taste_warm] == i) p = p == 9 ? 10 : 11;
		m->stat[i] = v * p / 10;
	}
	if (m->hp > m->stat[S_HP]) m->hp = m->stat[S_HP];
}

void mon_make(Mon *m, u16 id, u16 level)
{
	const MonDef *d = &mon_table[id];
	memset(m, 0, sizeof *m);
	m->id = id; m->level = min_(level, 100);
	m->iid = ++g.next_iid & 0x7FFF;
	m->exp = exp_for(level);
	for (u16 i = 0; i < N_STATS; i++) m->iv[i] = rnd(16);
	m->gender = d->male == 255 ? 2 : rnd(100) < d->male ? 0 : 1;
	m->bond = 25;
	m->taste_cold = rnd(6); m->taste_warm = rnd(6);
	m->exp_mod = 1;
	for (const u16 *p = d->moves; *p != 0xFFFF; p += 2)
		if (!(p[0] >> 8) && (p[0] & 255) <= level)
		{
			u16 k;
			for (k = 0; k < 4 && m->moves[k]; k++) if (m->moves[k] == p[1]) break;
			if (k < 4) m->moves[k] = p[1];
			else { m->moves[0] = m->moves[1]; m->moves[1] = m->moves[2]; m->moves[2] = m->moves[3]; m->moves[3] = p[1]; }
		}
	mon_stats(m);
	m->hp = m->stat[S_HP];
}

void mon_heal(Mon *m) { m->hp = m->stat[S_HP]; m->status = 0; }

const char *mon_name(const Mon *m)
{
	static char b[4][20]; static u16 i;
	if (m->name[0]) return m->name;
	i = (i + 1) & 3;
	format(b[i], TEXT(mon_table[m->id].name));
	return b[i];
}

u16 party_count(void) { u16 n = 0; while (n < PARTY && g.party[n].id) n++; return n; }
u16 party_alive(void) { u16 n = 0; for (u16 i = 0; i < PARTY; i++) n += g.party[i].id && g.party[i].hp; return n; }

u16 party_add(Mon *m)
{
	u16 n = party_count();
	if (n < PARTY) { g.party[n] = *m; return 1; }
	if (g.n_box < BOX) { g.box[g.n_box++] = *m; return 2; }
	return 0;
}

void party_remove(Mon *m)
{
	for (; m < g.party + PARTY - 1; m++) m[0] = m[1];
	m->id = 0;
}

void clean_party(void) { for (u16 i = 0; i < PARTY; i++) if (g.party[i].id && g.party[i].status && !status_table[g.party[i].status].stays) g.party[i].status = 0; }

#define BIT(a, i) ((a)[(i) >> 3] >> ((i) & 7) & 1)
void mon_seen(u16 id) { g.seen[id >> 3] |= 1 << (id & 7); }
void mon_caught(u16 id) { mon_seen(id); g.caught[id >> 3] |= 1 << (id & 7); }
u16 is_seen(u16 id) { return BIT(g.seen, id); }
u16 is_caught(u16 id) { return BIT(g.caught, id); }

// ---- techniques ------------------------------------------------------------------------------------------------------
u16 mon_learn(Mon *m, u16 t, u16 ask)
{
	u16 k;
	for (k = 0; k < 4; k++) if (m->moves[k] == t) return 0;
	txt_arg[ARG_NAME] = mon_name(m);
	for (k = 0; k < 4 && m->moves[k]; k++);
	if (k == 4)
	{
		if (!ask) { for (k = 0; k < 3; k++) m->moves[k] = m->moves[k + 1]; }
		else
		{
			static char b[24];
			format(b, TEXT(tech_table[t].name)); txt_arg[ARG_MOVE] = b;
			dialog(T_x_wants_to_learn);
			u16 o[5];
			for (k = 0; k < 4; k++) o[k] = tech_table[m->moves[k]].name;
			o[4] = T_x_do_not_learn;
			s16 r = choose(5, o, -1, -1, 1, 4);
			if (r < 0 || r == 4) { txt_arg[ARG_NAME] = mon_name(m); dialog(T_x_did_not_learn); return 0; }
			k = r;
		}
	}
	m->moves[k] = t;
	if (ask)
	{
		static char b[24];
		format(b, TEXT(tech_table[t].name)); txt_arg[ARG_MOVE] = b; txt_arg[ARG_NAME] = mon_name(m);
		sfx(SFX_LEVEL);
		dialog(T_x_learned);
	}
	return 1;
}

u16 mon_gain(Mon *m, u32 e)
{
	u16 up = 0;
	m->exp += e;
	if (m->exp > 1000000) m->exp = 1000000;
	while (m->level < 100 && m->exp >= exp_for(m->level + 1))
	{
		u16 h = m->stat[S_HP];
		m->level++; up++;
		mon_stats(m);
		if (m->hp) m->hp += m->stat[S_HP] - h;
	}
	return up;
}

void learn_levels(Mon *m, u16 from)             // everything taught by the levels gained since 'from'
{
	for (const u16 *p = mon_table[m->id].moves; *p != 0xFFFF; p += 2)
		if (!(p[0] >> 8) && (p[0] & 255) > from && (p[0] & 255) <= m->level) mon_learn(m, p[1], 1);
}

// ---- evolution -------------------------------------------------------------------------------------------------------
static u16 fits(Mon *m, const u16 *e)
{
	u16 a = e[4], n = 0;
	switch (e[3])
	{
	case 1: return is_day();
	case 2: return !is_day();
	case 3: return (g.day / 7) % 4 == a;
	case 4: return m->taste_warm == a;
	case 5: return m->bond > a;
	case 6: return m->bond == a;
	case 7: for (u16 i = 0; i < PARTY; i++) n |= g.party[i].id == a; return n;
	case 8: return g.steps >= a;
	case 9: for (u16 i = 0; i < 4; i++) n |= m->moves[i] == a; return n;
	case 10: for (u16 i = 0; i < PARTY; i++) n |= g.party[i].id && &g.party[i] != m && (mon_table[g.party[i].id].type[0] == a || mon_table[g.party[i].id].type[1] == a); return n && m->level >= 24;
	case 11: return m->gender == a;
	case 12: return (map->flags & MF_INSIDE) && m->level >= 24;
	case 13: return m->stat[S_DODGE] > m->stat[S_SPEED];
	case 14: return m->stat[S_DODGE] < m->stat[S_SPEED];
	case 15: return m->stat[S_DODGE] == m->stat[S_SPEED];
	}
	return 1;
}

u16 mon_evolves(Mon *m, u16 item)
{
	u16 n = 0, got = 0;
	for (const u16 *e = mon_table[m->id].evos; *e; e += 5)
	{
		if (e[2] != item || m->level < e[1]) continue;
		if (!item && !e[1] && !e[3]) continue;
		if (!fits(m, e)) continue;
		if (!rnd(++n)) got = e[0];              // any of the possible ones, with the same chance
	}
	return got;
}

void mon_evolve(Mon *m, u16 to)
{
	u16 lost = m->stat[S_HP] - m->hp;
	m->id = to;
	mon_stats(m);
	m->hp = m->stat[S_HP] > lost ? m->stat[S_HP] - lost : 1;
	mon_caught(to);
	for (const u16 *p = mon_table[to].moves; *p != 0xFFFF; p += 2) if (p[0] >> 8 == 2) mon_learn(m, p[1], 1);
}

// ---- monsters of the other characters ---------------------------------------------------------------------------------
static struct { u16 npc, id; u8 level, exp_mod, money_mod, plague; } pool[48];
static u16 n_pool;

void npc_mon_clear(void) { n_pool = 0; }
void npc_mon_add(u16 npc, u16 id, u16 level, u16 e, u16 mo)
{
	u16 have = 0;
	for (u16 i = 0; i < n_pool; i++) have += pool[i].npc == npc;
	if (n_pool == 48 || have >= PARTY) return;
	pool[n_pool].npc = npc; pool[n_pool].id = id; pool[n_pool].level = level; pool[n_pool].exp_mod = e; pool[n_pool].money_mod = mo; pool[n_pool++].plague = 0;
}

void npc_plague(u16 npc) { for (u16 i = 0; i < n_pool; i++) if (pool[i].npc == npc) pool[i].plague = 1; }

void npc_party(u16 npc)
{
	u16 k = 0;
	memset(foe, 0, sizeof foe);
	for (u16 i = 0; i < n_pool && k < PARTY; i++) if (pool[i].npc == npc)
	{
		mon_make(&foe[k], pool[i].id, pool[i].level);
		foe[k].exp_mod = pool[i].exp_mod; foe[k].money_mod = pool[i].money_mod; foe[k].plague = pool[i].plague;
		k++;
	}
}

void item_add(u16 it, s16 n)
{
	s16 v = g.bag[it] + n;
	g.bag[it] = clamp(v, 0, 99);
}
