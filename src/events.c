// Runs the events of the original maps: conditions are tested every frame, actions run side by side.
#include "game.h"

typedef struct { const Event *ev; const u16 *pc; u16 t; u8 state, on; } Ctx;
#define MAX_CTX 16
static Ctx ctx[MAX_CTX];
static u32 running[8];                          // one bit per event
static Ctx *talking;                            // who owns the dialog box
static u16 shop_of;
u16 tp_map, tp_x, tp_y, tp_dir, tp_on;
static u16 rev;                                 // changes when the map changes
#define PL (&chars[0])

void events_reset(void)
{
	memset(ctx, 0, sizeof ctx); memset(running, 0, sizeof running);
	talking = NULL; tp_on = 0; rev++;
	if (dlg.open) dlg.open = 0;
}

u16 events_busy(void) { return dlg.open; }

// ---- variables -------------------------------------------------------------------------------------------------------
s16 var_num(u16 v) { u16 x = g.vars[v]; return (x & 0xC000) == 0x4000 ? (s16)(x & 0x3FFF) - 0x2000 : 0; }
void var_set_num(u16 v, s16 n) { g.vars[v] = 0x4000 | ((clamp(n, -8191, 8191) + 0x2000) & 0x3FFF); }

Mon *mon_by_iid(u16 x)
{
	if (!(x & 0x8000)) return NULL;
	x &= 0x7FFF;
	for (u16 i = 0; i < PARTY; i++) if (g.party[i].id && g.party[i].iid == x) return &g.party[i];
	for (u16 i = 0; i < PARTY; i++) if (foe[i].id && foe[i].iid == x) return &foe[i];
	for (u16 i = 0; i < g.n_box; i++) if (g.box[i].iid == x) return &g.box[i];
	return NULL;
}

void party_status(void)
{
	s16 lost = 0;
	for (u16 i = 0; i < PARTY; i++) if (g.party[i].id) lost += g.party[i].stat[S_HP] - g.party[i].hp;
	var_set_num(V_party_lost_hp, lost);
}

static u16 compare(u16 op, s32 a, s32 b)
{
	switch (op) { case 0: return a < b; case 1: return a <= b; case 2: return a == b; case 3: return a != b; case 4: return a >= b; }
	return a > b;
}

// ---- conditions ------------------------------------------------------------------------------------------------------
static u16 healed(void)
{
	for (u16 i = 0; i < PARTY; i++) if (g.party[i].id && (g.party[i].hp < g.party[i].stat[S_HP] || g.party[i].status)) return 0;
	return 1;
}

static u16 test(const Event *e)
{
	const u16 *p = e->cond;
	while (1)
	{
		u16 op = *p++, r = 0;
		switch (op & 0x7FFF)
		{
		case C_END: return 1;
		case C_AT: r = (u16)(PL->x - e->x) < e->w && (u16)(PL->y - e->y) < e->h; break;
		case C_MOVED: r = just_moved; break;
		case C_FACING_TILE: r = (u16)(faces_x - e->x) < e->w && (u16)(faces_y - e->y) < e->h; break;
		case C_BUTTON: r = pressed_a; break;
		case C_TALK: { u16 n = *p++; if (pressed_a) {
			Char *c = char_find(n);
			r = c && !c->moving && c->x == (s16)faces_x && c->y == (s16)faces_y;
			if (c && !r && !c->moving) // over a counter
			{	s16 x = faces_x + DX[PL->dir], y = faces_y + DY[PL->dir];
				extern u16 is_wall(s16 x, s16 y);
				r = c->x == x && c->y == y && is_wall(faces_x, faces_y); } }
			break; }
		case C_FACING: r = PL->dir == *p++; break;
		case C_EXISTS: r = char_find(*p++) != NULL; break;
		case C_VAR: { u16 v = g.vars[*p++], w = *p++; r = w ? v == w : v != 0; break; }
		case C_OUTCOME: { u16 n = *p++; r = g.outcome[n] == *p++; break; }
		case C_OUTCOME_COUNT: { u16 n = *p++; r = g.wins[n] == *p++; break; }
		case C_DEFEATED: r = party_count() && !party_alive(); break;
		case C_HEALED: r = healed(); break;
		case C_ITEM: r = g.bag[*p++] != 0; break;
		case C_NAME: r = !strcmp(g.name, "ApexPlayer"); break;
		case C_SPRITE: { u16 k = *p++; r = k == 1 ? PL->sprite == SPRITE_SWIMMER : PL->hidden; break; }
		case C_ENVIRONMENT: r = g.env == *p++; break;
		case C_MUSIC: r = g.song == *p++; break;
		case C_TRACKER: r = g.trackers >> *p++ & 1; break;
		case C_PARTY_SIZE: { u16 o = *p++; r = compare(o, party_count(), *p++); break; }
		case C_NIGHT: r = is_night(); break;
		case C_DAYTIME: r = is_day(); break;
		case C_HAS_MONSTER: { u16 n = *p++; for (u16 i = 0; i < PARTY; i++) r |= g.party[i].id == n; break; }
		case C_MONEY: { u16 o = *p++; r = compare(o, g.money, *p++); break; }
		case C_MONEY_VAR: { u16 o = *p++; r = compare(o, g.money, var_num(*p++)); break; }
		case C_BILL: r = g.bill != 0; break;
		case C_STAGE: { u16 s = *p++; for (u16 i = 0; i < PARTY; i++) r |= g.party[i].id && mon_table[g.party[i].id].stage == s; break; }
		case C_INFECTED: {
			u16 k = *p++, a = 0, n = party_count();
			for (u16 i = 0; i < PARTY; i++) a += g.party[i].id && g.party[i].plague == 1;
			r = k == 0 ? n && a == n : k == 1 ? !a : a && a < n; break; }
		case C_COOLDOWN: { u16 n = *p++, d = g.vars[V_flower_day]; r = !d || g.day + 1 - var_num(V_flower_day) >= n; break; }
		case C_BOXED: { u16 o = *p++; r = compare(o, g.n_box, *p++); break; }
		case C_CAUGHT: r = is_caught(*p++); break;
		}
		if (op & C_NOT) r = !r;
		if (!r) return 0;
	}
}

// ---- actions ---------------------------------------------------------------------------------------------------------
#define NEXT(n) { c->pc += 1 + (n); c->state = 0; continue; }
#define AGAIN return

static void faint_home(void)                    // the place of the last rest, everybody healed
{
	tp_on = 1; tp_map = g.faint_map; tp_x = g.faint_x; tp_y = g.faint_y; tp_dir = 1;
	for (u16 i = 0; i < PARTY; i++) if (g.party[i].id) mon_heal(&g.party[i]);
}

static void encounter(u16 zone, u16 prob)
{
	if (!party_alive() || g.repel) return;
	if (rnd(10000) >= prob) return;
	u16 sum = 0;
	const u16 *z;
	for (z = zone_table[zone]; *z; z += 6) if (!z[1] || (z[1] == 1) == (is_day() != 0)) sum += z[0];
	if (!sum) return;
	u16 r = rnd(sum);
	for (z = zone_table[zone]; *z; z += 6)
	{
		if (z[1] && (z[1] == 1) != (is_day() != 0)) continue;
		if (r < z[0]) break;
		r -= z[0];
	}
	memset(foe, 0, sizeof foe);
	mon_make(&foe[0], z[4], z[2] + rnd(z[3] - z[2] + 1));
	foe[0].exp_mod = z[5]; foe[0].money_mod = 0;
	battle(0, 0);
}

static u16 path_wait(Ctx *c, Char *m)           // 1 when the walk is over
{
	if (!m) return 1;
	if (m->moving || m->path_n) return 0;
	return 1;
}

static void mode_menu(void) { screen_begin(); }

static void step(Ctx *c)
{
	static u16 opt_t[16];
	for (u16 guard = 0; guard < 60; guard++)
	{
		const u16 *p = c->pc;
		u16 start = rev;
		switch (*p)
		{
		case A_END: c->on = 0; { u16 i = c->ev - map->events; running[i >> 5] &= ~(1L << (i & 31)); } return;
		case A_DIALOG:
			if (tp_on) NEXT(2);
			if (!c->state) { if (talking || dlg.open) AGAIN; talking = c; c->state = 1; sprites_end(); dialog_open(p[1], p[2]); AGAIN; }
			if (!dialog_step()) AGAIN;
			talking = NULL;
			if (p[3] != A_CHOICE) window_rows(0);
			pressed_a = 0;
			NEXT(2);
		case A_CHOICE: case A_CHOOSE_MONSTER: {
			u16 n = p[2];
			s16 r;
			if (*p == A_CHOICE)
			{
				for (u16 i = 0; i < n && i < 16; i++) opt_t[i] = p[3 + i * 2];
				ui_overlay = 1;
				r = choose(n, opt_t, -1, -1, 0, 0);
				ui_overlay = 0;
				window_rows(0);
			}
			else
			{
				mode_menu();
				for (u16 i = 0; i < n; i++) opt_t[i] = mon_table[p[3 + i * 2]].name;
				r = choose(n, opt_t, 2, 2, 0, 0);
				screen_end();
			}
			g.vars[p[1]] = p[4 + r * 2];
			pressed_a = 0;
			NEXT(2 + n * 2); }
		case A_FACE: if (tp_on && !p[1]) tp_dir = p[2]; else { Char *m = char_find(p[1]); if (m) { if (m->moving) AGAIN; m->dir = p[2]; m->step = 0; } } NEXT(2);
		case A_FACE_TO: { Char *a = char_find(p[1]), *b = char_find(p[2]); if (a && b) a->dir = dir_to(a, b); NEXT(2); }
		case A_FACE_PLAYER: { Char *a = char_find(p[1]); if (a && sprite_table[a->sprite].frames > 1) a->dir = dir_to(a, PL); NEXT(1); }
		case A_ADD_MONSTER: case A_ADD_MONSTER_VAR: {
			u16 id = *p == A_ADD_MONSTER ? p[1] : value_text[g.vars[p[1]] & 0x3FFF].mon;
			if (!id) NEXT(5);
			if (p[3]) { npc_mon_add(p[3], id, p[2], p[4], p[5]); g.vars[V_add_monster] = 0x8000; NEXT(5); }
			Mon m; mon_make(&m, id, p[2]);
			m.exp_mod = 1; m.money_mod = 0;
			g.vars[V_add_monster] = 0x8000 | m.iid;
			party_add(&m); mon_caught(id);
			NEXT(5); }
		case A_CREATE_NPC: char_create(p[1], p[2], p[3]); NEXT(3);
		case A_SETVAR: g.vars[p[1]] = p[2]; if (p[1] == V_elianetalkedtoday) var_set_num(V_flower_day, g.day + 1); NEXT(2);
		case A_COPY_VAR: g.vars[p[1]] = g.vars[p[2]]; NEXT(2);
		case A_TELEPORT: if (!tp_on) { tp_on = 1; tp_map = p[1]; tp_x = p[2]; tp_y = p[3]; tp_dir = 4; } NEXT(3);
		case A_BATTLE:
			npc_party(p[1]);
			// Nobody fit to fight in the hospital, or after the confiscation: back to the cafe instead of the same talk for ever.
			if (foe[0].id && !party_alive() && (g.vars[V_blackout_no_monsters] == STR_true || (g.vars[V_party_sick] && !party_count()))) { faint_home(); AGAIN; }
			if (!foe[0].id || !party_alive()) NEXT(2);
			battle(p[1], p[2]);
			NEXT(2);
		case A_WILD:
			memset(foe, 0, sizeof foe);
			mon_make(&foe[0], p[1], p[2]); foe[0].exp_mod = p[3]; foe[0].money_mod = 0;
			if (p[4]) g.env = p[4] - 1;
			if (party_alive()) battle(0, 2);
			NEXT(4);
		case A_ENCOUNTER: { u16 z = p[1], q = p[2]; c->pc += 3; c->state = 0; encounter(z, q); continue; }
		case A_GRASS: grass_step(); NEXT(0);
		case A_LOCK: controls_locked = 1; NEXT(0);
		case A_UNLOCK: controls_locked = 0; NEXT(0);
		case A_PATHFIND: case A_PATH_TO: {
			Char *m = char_find(*p == A_PATHFIND ? p[1] : p[2]);
			u16 n = *p == A_PATHFIND ? 3 : 4;
			if (!m || tp_on) NEXT(n);
			if (!c->state)
			{
				if (m->moving) AGAIN;
				s16 x, y;
				if (*p == A_PATHFIND) { x = p[2]; y = p[3]; }
				else
				{
					Char *t = char_find(p[1]);
					if (!t) NEXT(n);
					u16 d = p[3] < 4 ? p[3] : dir_to(t, m);
					x = t->x + DX[d] * p[4]; y = t->y + DY[d] * p[4];
					m->dir = dir_to(m, t);
				}
				if (!m->speed) m->speed = 1;
				if (m == PL) m->speed = 1;
				m->locked = 1; c->t = 0;
				path_make(m, x, y);
				c->state = 1;
			}
			if (!path_wait(c, m)) { if (++c->t < 60 * 25) AGAIN; m->path_n = m->path_i = 0; if (m->moving) AGAIN; }       // never wait for ever
			m->locked = 0;
			NEXT(n); }
		case A_REMOVE_NPC: char_remove(p[1]); NEXT(1);
		case A_ADD_ITEM: item_add(p[1], p[2]); NEXT(2);
		case A_ADD_ITEM_VAR: { u16 it = value_text[g.vars[p[1]] & 0x3FFF].item; if (it) item_add(it, p[2]); NEXT(2); }
		case A_ENVIRONMENT: g.env = p[1]; NEXT(1);
		case A_WAIT: if (tp_on) NEXT(1); if (++c->t < p[1] && c->state) AGAIN; if (!c->state) { c->t = 0; c->state = 1; AGAIN; } NEXT(1);
		case A_STOP: { Char *m = char_find(p[1]); if (m) { m->path_n = m->path_i = 0; if (m->moving) AGAIN; } NEXT(1); }
		case A_MUSIC: g.song = p[1]; music(p[1]); NEXT(1);
		case A_SOUND: sfx(SFX_COIN); NEXT(1);
		case A_HEAL: case A_CURE:
			if (p[1]) { Mon *m = mon_by_iid(g.vars[p[1]]); if (m) { if (*p == A_HEAL) m->hp = m->stat[S_HP]; m->status = 0; } }
			else for (u16 i = 0; i < PARTY; i++) if (g.party[i].id) mon_heal(&g.party[i]);
			party_status();
			NEXT(1);
		case A_MON_ATTR: {
			Mon *m = mon_by_iid(g.vars[p[1]]);
			Mon *n = m;
			if (!n && g.vars[p[1]] == 0x8000) n = NULL;
			if (n && p[2] == 0) n->gender = p[3];
			if (n && p[2] == 1) { format(n->name, TEXT(p[3])); }
			NEXT(3); }
		case A_WANDER: { Char *m = char_find(p[1]); if (m) { m->wander = min_(250, max_(20, p[2])); m->bx0 = p[3] >> 8; m->by0 = p[3]; m->bx1 = p[4] >> 8; m->by1 = p[4]; } NEXT(4); }
		case A_ECONOMY: { Char *m = char_find(p[1]); if (m) m->shop = p[2]; shop_of = p[2]; NEXT(2); }
		case A_SHOP: { Char *m = char_find(p[1]); u16 s = m && m->shop ? m->shop : shop_of; if (s) shop_open(s, p[2]); NEXT(2); }
		case A_TRACKER: g.trackers |= 1L << p[1]; NEXT(1);
		case A_FADE: fade_out(p[1] / 2); fade_in(p[1] / 2); NEXT(1);
		case A_LAYER: set_layer(p[1]); NEXT(1);
		case A_SET_FAINT: g.faint_map = p[1]; g.faint_x = p[2]; g.faint_y = p[3]; NEXT(3);
		case A_FAINT:
			faint_home();
			NEXT(0);
		case A_PLAGUE:
			if (p[1]) npc_plague(p[1]);
			else for (u16 i = 0; i < PARTY; i++) if (g.party[i].id) g.party[i].plague = p[2];
			NEXT(2);
		case A_QUARANTINE:
			if (!p[1]) { for (s16 i = 0; i < PARTY; i++) if (g.party[i].id && g.party[i].plague == 1 && g.n_quarantine < QUARANTINE_MAX)
				{ g.party[i].plague = 2; g.quarantine[g.n_quarantine++] = g.party[i]; party_remove(&g.party[i]); i--; } }
			else for (u16 n = p[2]; n && g.n_quarantine; n--) { Mon m = g.quarantine[g.n_quarantine - 1]; m.plague = 2; if (!party_add(&m)) break; g.n_quarantine--; }
			NEXT(2);
		case A_ADD_TECH: { Mon *m = mon_by_iid(g.vars[p[1]]); if (m) mon_learn(m, p[2], 0); NEXT(2); }
		case A_PICK_MONSTER: {
			s16 i = pick_monster(p[2], p[3], p[2] == 0);
			g.vars[p[1]] = i == -2 ? STR_no_options : i < 0 ? STR_no_choice : 0x8000 | g.party[i].iid;
			pressed_a = 0;
			NEXT(3); }
		case A_PARTY_IDS: {
			Mon *m = g.party;
			if (p[1]) { npc_party(p[1]); m = foe; }
			for (u16 i = 0; i < PARTY; i++) if (m[i].id) g.vars[V_iid_slot_0 + i] = 0x8000 | m[i].iid;
			NEXT(1); }
		case A_MONEY: case A_MONEY_VAR: { s32 v = *p == A_MONEY ? (s16)p[1] : var_num(p[1]); if (v >= 0 || g.money >= -v) g.money += v; if (g.money > 999999) g.money = 999999; NEXT(1); }
		case A_BILL_VAR: {
			s32 v = p[2] ? (s32)g.bill * var_num(p[1]) / 100 : var_num(p[1]);
			if (v < 0 && g.bill < -v) g.bill = 0; else g.bill += v;
			NEXT(2); }
		case A_TRADE: {
			Mon *m = mon_by_iid(g.vars[p[1]]);
			if (m)
			{
				u16 was = m->id, iid = m->iid;
				Mon n; mon_make(&n, p[2], m->level); n.iid = iid; *m = n;
				mon_caught(p[2]);
				trade_show(was, p[2]);
			}
			NEXT(2); }
		case A_MISSION: NEXT(0);
		case A_AUTOSAVE: game_save(); NEXT(0);
		case A_TEMPLATE: player_look(p[1]); NEXT(1);
		case A_SEEN: mon_seen(p[1]); if (p[2]) mon_caught(p[1]); NEXT(2);
		case A_REMOVE_COLLISION: remove_collision(); NEXT(1);
		case A_JOURNAL: screen_begin(); journal_show(p[1]); screen_end(); pressed_a = 0; NEXT(1);
		case A_BUBBLE: { Char *m = char_find(p[1]); if (m) m->bubble = p[2]; NEXT(2); }
		case A_CAMERA:
			if (p[1] == 0xFFFF) cam_fixed = 0;
			else { cam_x = p[1] * 16 + 8 - 160; cam_y = p[2] * 16 + 8 - 112; cam_fixed = 1; }
			NEXT(2);
		case A_BACKDROP: backdrop(p[1], p[2]); NEXT(2);
		case A_REMOVE_MONSTER: { Mon *m = mon_by_iid(g.vars[p[1]]); if (m && m >= g.party && m < g.party + PARTY) party_remove(m); NEXT(1); }
		case A_RADIO: NEXT(0);
		case A_TILE_ANIM: sfx(SFX_CATCH); NEXT(2);
		case A_RANDOM_VAR: {
			u16 n = p[2], s = 0, r;
			for (u16 i = 0; i < n; i++) s += p[4 + i * 2];
			r = rnd(s);
			for (u16 i = 0; i < n; i++) { if (r < p[4 + i * 2]) { g.vars[p[1]] = p[3 + i * 2]; break; } r -= p[4 + i * 2]; }
			NEXT(2 + n * 2); }
		case A_RANDOM_INT: var_set_num(p[1], p[2] + rnd(p[3] - p[2] + 1)); NEXT(3);
		case A_PC: pc_open(); pressed_a = 0; NEXT(0);
		case A_DAYCARE: daycare_open(); pressed_a = 0; NEXT(0);
		case A_DOJO: dojo(p[1], p[2]); pressed_a = 0; NEXT(2);
		case A_NEGATE: var_set_num(p[1], -var_num(p[1])); NEXT(1);
		case A_VAR_OP: {
			s32 a = var_num(p[1]), b = p[3] ? (s16)p[4] : var_num(p[4]);
			a = p[2] == 0 ? a + b : p[2] == 1 ? a - b : p[2] == 2 ? a * b : b ? a / b : 0;
			var_set_num(p[5], min_(a, 8191));
			NEXT(5); }
		case A_RENAME_MONSTER: { Mon *m = mon_by_iid(g.vars[p[1]]); if (m) { screen_begin(); keyboard(m->name, T_input_monster_name, mon_name(m)); screen_end(); } pressed_a = 0; NEXT(1); }
		case A_RENAME_PLAYER: screen_begin(); keyboard(g.name, T_input_name, g.name); screen_end(); pressed_a = 0; NEXT(0);
		case A_TASTE: { Mon *m = mon_by_iid(g.vars[p[1]]); if (m) { u8 *t = p[2] ? &m->taste_warm : &m->taste_cold; *t = (*t + 1 + rnd(5)) % 6; mon_stats(m); } NEXT(2); }
		case A_INFO: { Mon *m = mon_by_iid(g.vars[p[1]]); if (m) var_set_num(p[2], m->level); NEXT(2); }
		case A_PARTY_STATUS: party_status(); NEXT(0);
		case A_MOVE: { Char *m = char_find(p[1]); if (m) { if (!c->state) { if (m->moving) AGAIN; path_make(m, m->x + DX[p[2]], m->y + DY[p[2]]); c->state = 1; } if (!path_wait(c, m)) AGAIN; } NEXT(2); }
		case A_POSITION: { Char *m = char_find(p[1]); if (m) { m->x = p[2]; m->y = p[3]; m->px = m->x * 16; m->py = m->y * 16; m->moving = 0; } NEXT(3); }
		case A_RUN: { Char *m = char_find(p[1]); if (m) m->speed = 2; NEXT(1); }
		}
		if (rev != start) return;
		SYS_die("event code");
	}
}

// ---- rules that apply everywhere (spyder.yaml) -----------------------------------------------------------------------
static void everywhere(void)
{
	extern u16 boulder_smash(void);
	extern u16 water_at(s16 x, s16 y);
	if (dlg.open || tp_on || controls_locked) return;
	if (pressed_a && g.bag[ITEM_SURFBOARD] && !g.swimming && water_at(faces_x, faces_y))
	{
		pressed_a = 0;
		dialog(T_itsswimmingtime);
		ui_overlay = 1; u16 y = choose_yes(); ui_overlay = 0;
		window_rows(0);
		if (y) { g.swimming = 1; path_make(PL, faces_x, faces_y); player_look(1); }
	}
	if (pressed_a && g.bag[ITEM_SLEDGEHAMMER] && boulder_smash()) { pressed_a = 0; dialog(T_spyder_successful_boulder); window_rows(0); }
	if (just_moved)
	{
		if (g.swimming) { if (!water_at(PL->x, PL->y)) { g.swimming = 0; player_look(0); } else g.env = is_night() ? ENV_NIGHT_OCEAN : ENV_OCEAN; }
		if (g.repel && !--g.repel) { dialog(T_x_repel_end); window_rows(0); }
		if (g.bag[ITEM_FRIENDSHIP_SCROLL] && g.steps % 1000 == 0) for (u16 i = 0; i < PARTY; i++) if (g.party[i].id && g.party[i].bond < 100) g.party[i].bond++;
		if (party_count() && !party_alive())
		{
			if (map->flags & MF_CLINIC) { if (PL->y >= map->h - 2) { PL->path_n = 0; dialog(T_heal_before_leave); window_rows(0); path_make(PL, PL->x, PL->y - 1); } }
			else
			{
				faint_home();
			}
		}
	}
}

void events_run(void)
{
	const Event *e = map->events;
	everywhere();
	// Steps, the A button and the first frames of a map test every event; the other frames take turns with halves.
	static u16 half, full, seen_rev;
	if (seen_rev != rev) { seen_rev = rev; full = 4; }
	half ^= 1;
	const u16 all = just_moved || pressed_a || full;
	if (full) full--;
	for (u16 i = 0; i < map->n_events; i++, e++)
	{
		if (!all && (i & 1) != half) continue;
		if (running[i >> 5] >> (i & 31) & 1) continue;
		if (!test(e)) continue;
		for (u16 k = 0; k < MAX_CTX; k++) if (!ctx[k].on)
		{
			ctx[k].ev = e; ctx[k].pc = e->act; ctx[k].state = 0; ctx[k].t = 0; ctx[k].on = 1;
			running[i >> 5] |= 1L << (i & 31);
			break;
		}
	}
	pressed_a = 0;
	for (u16 k = 0; k < MAX_CTX; k++) if (ctx[k].on) { u16 r = rev; step(&ctx[k]); if (r != rev) return; }
	if (tp_on && !PL->moving)
	{
		sfx(SFX_STAIRS);
		fade_out(16);
		map_load(tp_map, tp_x, tp_y, tp_dir);
		events_run();                           // characters and music of the new place appear before the picture
		if (!tp_on) { for (u16 i = 0; i < 8; i++) { world_frame(); frame(); } fade_in(16); }
	}
}

void world_loop(void)
{
	while (1)
	{
		world_frame();
		events_run();
		frame();
	}
}
