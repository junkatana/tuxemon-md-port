// Battles, with the rules of the original: techniques recharge instead of running out, each monster has at most one status.
#include "game.h"

typedef struct {
	Mon *m;
	u8 type[2], cool[4], away, turns, halved, confused;
	s8 stage[N_STATS];
	u16 land, later, later_n;               // technique that ends a disappearance; delayed technique and its turns
	u8 team, hit_by, hit_ok;                // technique range received this turn
	u16 hit_tech;
	s16 x, y, show, blink;                  // picture
	u16 tile, pal, w, h, bar;
} Side;
static Side sd[2];                              // 0 player, 1 opponent
u16 in_battle_now;                              // read by the tests
static u16 wild, foe_npc, runs, result, used_mask, turn;
static u16 anim_on, anim_tile, anim_x, anim_y;
static u32 prize;
extern void learn_levels(Mon *m, u16 from);

#define T_SCENE 16
#define T_FOE 760
#define T_OWN 824
#define T_ANIM 920
#define T_BAR 1056
#define GREEN_ 9
#define YELLOW_ 10

// ---- picture ---------------------------------------------------------------------------------------------------------
static void draw(void)
{
	sprites_begin();
	if (anim_on) for (u16 i = 0; i < 4; i++) sprite_add(anim_x + (i >> 1) * 32, anim_y + (i & 1) * 32, SPRITE_SIZE(4, 4), TILE_ATTR_FULL(PAL3, 1, 0, 0, anim_tile + i * 16));
	for (u16 k = 0; k < 2; k++)
	{
		Side *s = &sd[k];
		if (!s->show || (s->blink && (s->blink-- & 2))) continue;
		u16 t = s->tile;
		for (s16 x = 0; x < s->w; x += 32) for (s16 y = 0; y < s->h; y += 32, t += 16) sprite_add(s->x + x, s->y + y, SPRITE_SIZE(4, 4), TILE_ATTR_FULL(s->pal, 0, 0, 0, t));
	}
	sprites_end();
}

static void bframe(void) { draw(); frame(); }
static void bwait(u16 n) { while (n--) bframe(); }

static void say(const char *t)                  // a message that goes on by itself
{
	strcpy((char *)scratch, t);
	char *p = (char *)scratch;
	while (*p)
	{
		char *e = p; while (*e && *e != 10) e++;
		char c = *e; *e = 0;
		win_box(0, 21, 40, 7);
		u16 x = 1, y = 22;
		for (char *w = p; *w; )
		{
			u16 n = 0; while (w[n] && w[n] != ' ') n++;
			if (x > 1 && x + n > 39) { x = 1; y += 2; if (y > 26) break; }
			for (u16 i = 0; i < n; i++) { win_put(x++, y, (UI_ATTR | T_FONT) + (u8)w[i] - 32); if (!(pad & (BUTTON_A | BUTTON_C)) && (i & 1)) bframe(); }
			w += n; if (*w) { w++; x++; }
		}
		for (u16 i = 0; i < 50; i++) { bframe(); if ((pad_new & (BUTTON_A | BUTTON_C | BUTTON_B)) || ((pad & BUTTON_B) && i > 6)) break; }
		*e = c; p = c ? e + 1 : e;
	}
}

static void sayf(u16 text) { char b[300]; format(b, TEXT(text)); say(b); }
static const char *own(u16 t) { static char b[4][24]; static u16 i; i = (i + 1) & 3; format(b[i], TEXT(t)); return b[i]; }

// The panels are composed in memory and sent whole during the vertical blank, so that they never appear half drawn.
static u16 panel[2][7 * 18], *panel_to; static u16 panel_x, panel_y;
static void put(u16 x, u16 y, u16 t) { if (panel_to) panel_to[(y - panel_y) * 18 + x - panel_x] = t; else VDP_setTileMapXY(BG_A, t, x, y); }
static void print(u16 x, u16 y, const char *s) { for (; *s; s++) put(x++, y, (UI_ATTR | T_FONT) + (u8)*s - 32); }
static void print_n(u16 x, u16 y, s16 n, u16 d) { char b[8], *e = put_num(b, n); s16 q = d - (e - b); while (q-- > 0) put(x++, y, UI_ATTR | T_FONT); print(x, y, b); }

static void box(u16 x, u16 y, u16 w, u16 h)
{
	const u16 f = UI_ATTR | T_FRAME;
	for (u16 j = 0; j < h; j++) for (u16 i = 0; i < w; i++) put(x + i, y + j, f + (j == 0 ? 0 : j == h - 1 ? 6 : 3) + (i == 0 ? 0 : i == w - 1 ? 2 : 1));
}

static void bar(u16 x, u16 y, u16 tiles, u32 v, u32 max, s16 colour)        // colour < 0: by amount
{
	u16 px = max ? (v * (tiles * 8) + max - 1) / max : 0;
	if (px > tiles * 8) px = tiles * 8;
	u16 c = colour >= 0 ? colour : px * 2 > tiles * 8 ? 0 : px * 5 > tiles * 8 ? 1 : 2;
	for (u16 i = 0; i < tiles; i++) { u16 n = min_(px, 8); px -= n; put(x + i, y, UI_ATTR | (T_BAR + c * 9 + n)); }
}

static void hud(u16 k)
{
	Side *s = &sd[k]; Mon *m = s->m;
	u16 x = k ? 1 : 21, y = k ? 1 : 14, rows = k ? 5 : 7;
	panel_to = panel[k]; panel_x = x; panel_y = y;
	box(x, y, 18, rows);
	print(x + 1, y + 1, mon_name(m));
	put(x + 13, y + 1, (UI_ATTR | T_FONT) + (m->gender == 0 ? CH_MALE : m->gender == 1 ? CH_FEMALE : 32) - 32);
	print_n(x + 14, y + 1, m->level, 3);
	print(x + 1, y + 2, own(T_x_hp));
	bar(x + 4, y + 2, 13, s->bar, m->stat[S_HP], -1);
	if (m->status) { char b[12]; strncpy(b, own(status_table[m->status].name), 10); b[10] = 0; if (k) b[9] = 0; print(x + (k ? 8 : 1), y + (k ? 3 : 4), b); }
	if (!k)
	{
		print_n(x + 8, y + 3, s->bar, 4); print(x + 12, y + 3, "/"); print_n(x + 13, y + 3, m->stat[S_HP], 4);
		u32 a = exp_for(m->level), b = exp_for(m->level + 1);
		print(x + 1, y + 5, "Exp"); bar(x + 5, y + 5, 12, m->exp > a ? m->exp - a : 0, b - a, 3);
	}
	else
	{
		u16 n = 0;
		for (u16 i = 0; i < PARTY; i++) if (foe[i].id && !wild) put(x + 1 + n++, y + 3, (UI_ATTR | T_FONT) + (foe[i].hp ? CH_STAR : CH_TIMES) - 32);
		if (wild && is_caught(m->id)) put(x + 1, y + 3, (UI_ATTR | T_FONT) + CH_STAR - 32);
	}
	panel_to = NULL;
	for (u16 j = 0; j < rows; j++) DMA_queueDma(DMA_VRAM, panel[k] + j * 18, VA + (y + j) * 128 + x * 2, 18, 2);
}

static void hud_clear(u16 k) { u16 x = k ? 1 : 21, y = k ? 1 : 14; for (u16 j = 0; j < 7; j++) for (u16 i = 0; i < 18; i++) put(x + i, y + j, 0); }

static void bars_move(void)                     // the bars run to the new values
{
	u16 go = 1;
	while (go)
	{
		go = 0;
		for (u16 k = 0; k < 2; k++)
		{
			Side *s = &sd[k];
			if (!s->m || s->bar == s->m->hp) continue;
			u16 st = max_(1, s->m->stat[S_HP] >> 5);
			if (s->bar < s->m->hp) s->bar = min_(s->m->hp, s->bar + st); else s->bar = s->bar > s->m->hp + st ? s->bar - st : s->m->hp;
			bar(k ? 5 : 25, k ? 3 : 16, 13, s->bar, s->m->stat[S_HP], -1);
			if (!k) print_n(29, 17, s->bar, 4);
			go = 1;
		}
		if (go) bframe();
	}
}

static void load_mon(u16 k)
{
	Side *s = &sd[k];
	const MonDef *d = &mon_table[s->m->id];
	lz4w_unpack(d->gfx, scratch);
	s->tile = k ? T_FOE : T_OWN;
	s->w = s->h = 64; s->x = k ? 216 : 46; s->y = k ? 34 : 104;
	s->pal = k ? PAL1 : PAL2;
	tiles_load(s->tile, scratch + (k ? 0 : 2048), 64);
	pal_set(k ? 17 : 33, d->pal, 15); pal_show();
}

static void enter(u16 k, Mon *m)                // sends a monster to the field
{
	Side *s = &sd[k];
	u16 team = s->team;
	memset(s, 0, sizeof *s);
	s->m = m; s->team = team; s->bar = m->hp;
	memcpy(s->type, mon_table[m->id].type, 2);
	load_mon(k);
	if (k) { mon_seen(m->id); used_mask = 0; }
	for (u16 i = 0; i < PARTY; i++) if (sd[0].m == &g.party[i]) used_mask |= 1 << i;
	s->show = 1; s->blink = 16;
	cry(m->id);
	hud(k);
	bwait(20);
}

// ---- numbers ---------------------------------------------------------------------------------------------------------
static u16 stat(Side *s, u16 i)
{
	u32 v = s->m->stat[i];
	if (s->m->status) v = v * status_table[s->m->status].stat[i] >> 1;
	s16 n = s->stage[i];
	if (n > 0) v = v * (2 + n) >> 1; else if (n < 0) v = v * 2 / (2 - n);
	return max_(1, min_(v, 9999));
}

static u16 affinity(const u8 *a, const u8 *d)   // sixteenths
{
	u16 m = 16;
	for (u16 i = 0; i < 2; i++) for (u16 j = 0; j < 2; j++) if (a[i] && d[j]) m = m * element_chart[a[i]][d[j]] >> 1;
	return clamp(m, 4, 64);
}

static u16 damage(const TechDef *t, const u8 *type, Side *u, Side *d, u16 power, u16 *mult)
{
	u32 s; u16 r = 1, m = affinity(type, d->type);
	if (mult) *mult = m;
	if (!t->range) return 0;
	if (t->range == RANGE_RELIABLE) s = 7 + u->m->level;
	else
	{
		s = (u32)stat(u, t->range <= 2 ? S_MELEE : S_RANGED) * (7 + u->m->level);
		r = stat(d, t->range == 1 || t->range == 4 ? S_ARMOUR : S_DODGE);
	}
	if (u->halved && (u->halved == 1) == (t->range >= 3)) power >>= 1;      // held: distant ones; stuck: close ones
	s = s * power / 5 * m / 64;             // power is in twentieths, the multiplier in sixteenths
	s /= r;
	return min_(s, 9999);
}

u16 root(u32 n) { u32 r = 0, b = 1UL << 30; while (b > n) b >>= 2; while (b) { if (n >= r + b) { n -= r + b; r = (r >> 1) + b; } else r >>= 1; b >>= 2; } return r; }

// ---- status ----------------------------------------------------------------------------------------------------------
static void hurt(Side *s, u16 n) { s->m->hp = s->m->hp > n ? s->m->hp - n : 0; }
static void cure(Side *s, u16 n) { s->m->hp = min_(s->m->stat[S_HP], s->m->hp + n); }

static void name_args(Side *u, Side *t) { txt_arg[ARG_USER] = mon_name(u->m); txt_arg[ARG_TARGET] = mon_name(t->m); txt_arg[ARG_NAME] = mon_name(t->m); }

static void set_status(Side *s, u16 n)
{
	s->m->status = n; s->turns = 0; s->halved = 0; s->confused = 0;
	hud(s == &sd[1]);
}

static u16 give(Side *s, u16 n)                 // follows the rules of replacement between statuses
{
	u16 c = s->m->status;
	if (!s->m->hp || c == n) return 0;
	if (c)
	{
		u16 r = status_table[n].kind == 1 ? status_table[c].on_pos : status_table[n].kind == 2 ? status_table[c].on_neg : 0;
		if (!r) return 0;
		if (r == 2) { set_status(s, 0); return 0; }
	}
	set_status(s, n);
	txt_arg[ARG_TARGET] = txt_arg[ARG_NAME] = mon_name(s->m);
	sfx(SFX_STATUS);
	if (status_table[n].gain) sayf(status_table[n].gain);
	return 1;
}

static void end_status(Side *s, Side *o)        // at the end of every turn
{
	Mon *m = s->m;
	u16 st = m->status, hp = m->stat[S_HP], did = 0;
	if (!st || !m->hp) return;
	s->turns++;
	name_args(o, s);
	const TechDef *t = &tech_table[s->hit_tech];
	u16 was_hit = s->hit_by && s->hit_ok && o->m->hp, n;
	switch (st)
	{
	case ST_BURN: case ST_POISON:
		n = hp / 8;
		for (u16 i = 0; i < 2; i++) { if (s->type[i] == (st == ST_BURN ? EL_FIRE : EL_VENOM)) n = 0; else if (st == ST_BURN && s->type[i] == EL_FROST && n) n = hp / 4; }
		if (!n) { set_status(s, 0); break; }
		hurt(s, n); did = 1; break;
	case ST_LIFELEECH: if (o->m->hp) { n = min_(hp / 16, min_(m->hp, o->m->stat[S_HP] - o->m->hp)); hurt(s, n); cure(o, n); did = n; } break;
	case ST_LIFEGIFT: if (o->m->hp) { n = min_(hp / 16, min_(m->hp, o->m->stat[S_HP] - o->m->hp)); hurt(o, n); cure(s, n); did = n; } break;
	case ST_RECOVER: n = min_(hp / 16, hp - m->hp); cure(s, n); did = n; break;
	case ST_WASTING: hurt(s, hp / 16 * s->turns); did = 1; break;
	case ST_PRICKLY: if (was_hit && (t->range == 1 || t->range == 2)) { hurt(o, hp / 8); did = 1; } break;
	case ST_FEEDBACK: if (was_hit && (t->range == 3 || t->range == 4)) { hurt(o, hp / 8); did = 1; } break;
	case ST_ELEMENTALSHIELD: if (was_hit && !t->range) { hurt(o, hp / 16); did = 1; } break;
	case ST_RETALIATE: case ST_REVENGE: if (was_hit && t->range) { n = damage(t, t->type, o, s, t->power, NULL); hurt(o, n); if (st == ST_REVENGE) cure(s, n); did = 1; } break;
	case ST_GRABBED: s->halved = 1; break;
	case ST_STUCK: s->halved = 2; break;
	}
	if (did && status_table[st].tick) { sayf(status_table[st].tick); bars_move(); }
	if (m->status == ST_RECOVER && m->hp >= hp) { set_status(s, 0); sayf(T_combat_state_recover_failure); }
}

static void hold_on(Side *s)                    // "diehard"
{
	if (s->m->status != ST_DIEHARD) return;
	name_args(s, s);
	if (!s->m->hp) { s->m->hp = 1; set_status(s, 0); sayf(T_combat_state_diehard_tech); bars_move(); }
	else if (s->m->hp == 1) { set_status(s, 0); sayf(T_combat_state_diehard_end); }
}

// ---- techniques ------------------------------------------------------------------------------------------------------
static void animate(const TechDef *t, Side *u, Side *d)
{
	sfx(SFX_TECH + t->sfx);
	if (t->damage && t->range && t->range <= 2 && !u->away) { s16 v = u == &sd[0] ? 4 : -4; for (u16 i = 0; i < 12; i++) { u->x += i < 6 ? v : -v; bframe(); } }
	if (!t->anim) return;
	const AnimDef *a = &anim_table[t->anim - 1];
	Side *w = (t->target & 2) ? d : u;
	pal_set(49, a->pal, 8); pal_show();
	anim_x = w->x; anim_y = min_(w->y, 104);
	for (u16 i = 0; i < a->frames; i++)
	{
		u16 b = T_ANIM + (i & 1) * 64;
		lz4w_unpack(a->data[i], scratch);
		DMA_queueDma(DMA_VRAM, scratch, b * 32, 1024, 2);
		bframe();
		anim_tile = b; anim_on = 1;
		bwait(a->ticks - 1);
	}
	anim_on = 0;
}

static void change_stage(Side *s, u16 i, s16 n)
{
	s->stage[i] = clamp(s->stage[i] + n, -6, 6);
	txt_arg[ARG_TARGET] = mon_name(s->m); txt_arg[ARG_STATUS] = own(stat_names[i]);
	sayf(n >= 2 ? T_combat_state_stat_rose_greatly : n > 0 ? T_combat_state_stat_rose : n <= -2 ? T_combat_state_stat_fell_greatly : T_combat_state_stat_fell);
}

static u16 time_power(u16 a, u16 peak, u16 b, u16 max)          // healing by the hour, in tenths
{
	s16 h = game_hour, e = b;
	if (e < (s16)a) e += 24;
	if (h < (s16)a) h += 24;
	if ((s16)peak < (s16)a) peak += 24;
	if (h >= e) return 0;
	s16 d = abs(h - (s16)peak), half = (e - a) / 2;
	if (d > half) d = (e - a) - d;
	return max * 5 * (half * half - d * d) / (half * half);
}

static void use(Side *u, Side *d, u16 id, u16 landing)
{
	const TechDef *t = &tech_table[id];
	u8 type[2] = {t->type[0], t->type[1]};
	u16 hit = rnd(100), ok = t->accuracy > hit, did = 0, total = 0, mult = 16, power = t->power;
	s16 start = u->m->status;
	name_args(u, d);
	txt_arg[ARG_NAME] = txt_arg[ARG_MOVE] = own(t->name);
	sayf(t->use);
	if (d->away && (t->target & 2) && !landing) { sayf(t->bad); return; }
	if (landing) { u->away = 0; u->show = 1; }
	if (ok || t->fx[0] == OP_SPLASH) animate(t, u, d);
	d->hit_by = t->range + 1; d->hit_tech = id; d->hit_ok = ok;
	for (const u8 *p = t->fx; *p; p += 4)
	{
		u16 lucky = ok && t->potency > rnd(100);
		Side *w[2]; u16 n = 0;
		if (p[0] == OP_GIVE) { if (p[2] & 2) w[n++] = d; if (p[2] & 1) w[n++] = u; }
		else if (p[0] == OP_REMOVE) { if (p[2] & 2) w[n++] = d; if (p[2] & 1) w[n++] = u; }
		else { u16 a = p[1]; if (p[0] == OP_HEALING && !a) a = t->target; if (a & 2) w[n++] = d; if (a & 1) w[n++] = u; }
		name_args(u, d);
		switch (p[0])
		{
		case OP_DAMAGE: case OP_SPLASH: {
			if (!ok && p[0] == OP_DAMAGE) break;
			u16 v = damage(t, type, u, d, power, &mult);
			if (!ok) v /= p[1];
			if (v) { hurt(d, v); total += v; d->blink = 20; did = 1; bars_move(); if (!ok) sayf(T_combat_splash_partial); }
			break; }
		case OP_MULTIATTACK: {
			u16 k = 0;
			while (k < p[1] && t->accuracy > rnd(100)) { u16 v = damage(t, type, u, d, power, &mult); hurt(d, v); total += v; d->blink = 12; sfx(SFX_HIT); bars_move(); k++; }
			if (k) { did = 1; d->hit_ok = 1; }
			break; }
		case OP_GIVE: if (lucky) { did = 1; for (u16 i = 0; i < n; i++) give(w[i], p[1]); } break;
		case OP_STATCHANGE: if (lucky) { did = 1; for (u16 i = 0; i < n; i++) change_stage(w[i], p[2], (s16)p[3] - 8); } break;
		case OP_HEALING: if (ok) for (u16 i = 0; i < n; i++) {
			txt_arg[ARG_NAME] = mon_name(w[i]->m); did = 1;
			if (w[i]->m->hp >= w[i]->m->stat[S_HP]) { sayf(T_combat_full_health); continue; }
			cure(w[i], 7 + w[i]->m->level * t->healing / 10); sfx(SFX_HEAL); bars_move(); sayf(T_combat_state_healed); } break;
		case OP_PHOTOGENESIS: if (ok && !(map->flags & MF_INSIDE)) {
			u16 v = (u32)(7 * 10 + u->m->level * t->healing) * time_power(p[1], p[2], p[3], mon_table[u->m->id].shape[S_HP]) / 100;
			if (v) { did = 1; cure(u, v); txt_arg[ARG_NAME] = mon_name(u->m); bars_move(); sayf(T_combat_state_healed); } } break;
		case OP_SWITCH: if (ok) for (u16 i = 0; i < n; i++) {
			u16 e = p[2] ? p[2] : 1 + rnd(N_ELEMENTS);
			w[i]->type[0] = e; w[i]->type[1] = 0; did = 1;
			txt_arg[ARG_TARGET] = mon_name(w[i]->m); txt_arg[ARG_ITEM] = own(element_names[e]); sayf(T_combat_state_switch); } break;
		case OP_REVERSE: if (ok) { did = 1; for (u16 i = 0; i < n; i++) memcpy(w[i]->type, mon_table[w[i]->m->id].type, 2); } break;
		case OP_DISAPPEAR: u->away = 1; u->show = 0; u->land = p[2] << 8 | p[3]; did = 1; break;
		case OP_PROP_HEALING: if (ok) { did = 1; for (u16 i = 0; i < n; i++) cure(w[i], (u32)u->m->stat[S_HP] * p[2] / 100); bars_move(); } break;
		case OP_PROP_DAMAGE: if (ok) { did = 1; u16 v = (u32)d->m->stat[S_HP] * p[2] / 100; for (u16 i = 0; i < n; i++) { hurt(w[i], v); w[i]->blink = 16; } bars_move(); } break;
		case OP_REMOVE: if (lucky) { did = 1; for (u16 i = 0; i < n; i++) if (w[i]->m->status && (!p[1] || status_table[w[i]->m->status].kind == p[1])) set_status(w[i], 0); } break;
		case OP_FORESIGHT: if (!landing) { u->later = id; u->later_n = p[1]; did = 1; } break;
		case OP_COOLDOWN_MODIFIER: if (ok) { did = 1; for (u16 i = 0; i < n; i++) for (u16 k = 0; k < 4; k++) {
			const TechDef *q = &tech_table[w[i]->m->moves[k]];
			if (!w[i]->m->moves[k] || (p[3] ? q->range + 1 != p[3] : !q->damage)) continue;
			if (!p[2]) { if (w[i]->cool[k]) w[i]->cool[k]--; } else w[i]->cool[k] = min_(5, w[i]->cool[k] + p[2]); } } break;
		case OP_MOVE_TYPE: memcpy(type, p[1] == 1 ? u->type : d->type, 2); did = 1; break;
		case OP_SACRIFICE: if (ok) { did = 1; hurt(d, (u32)u->m->hp * p[1] / 100); u->m->hp = 0; d->blink = 16; bars_move(); } break;
		case OP_LIFE_SHARE: if (ok) { did = 1; u16 v = (u->m->hp + d->m->hp) / 2; u->m->hp = min_(v, u->m->stat[S_HP]); d->m->hp = min_(v, d->m->stat[S_HP]); bars_move(); } break;
		case OP_LIFE_SWAP: if (ok) { did = 1; u16 a = u->m->hp, b = d->m->hp; u->m->hp = min_(b, u->m->stat[S_HP]); d->m->hp = min_(a, d->m->stat[S_HP]); bars_move(); } break;
		case OP_MONEY: {
			u16 v = damage(t, type, u, d, power, &mult);
			if (ok) { did = 1; if (u == &sd[0]) g.money += v; char b[12]; b[0] = '$'; put_num(b + 1, v); txt_arg[ARG_AMOUNT] = b; txt_arg[ARG_NAME] = mon_name(u->m); sfx(SFX_COIN); sayf(T_combat_state_gold); }
			else { hurt(u, v); bars_move(); }
			break; }
		case OP_TRANSFER: if (ok) { Side *a = p[2] ? u : d, *b = p[2] ? d : u; if (a->m->status == p[1]) { set_status(a, 0); give(b, p[1]); did = 1; } } break;
		case OP_PLAGUE: if (d->m->plague) break; if (rnd(8)) { sayf(T_combat_state_plague3); } else { d->m->plague = 1; sayf(T_combat_state_plague4); } did = 1; break;
		case OP_SCOPE: did = 1; break;
		}
	}
	name_args(u, d);
	txt_arg[ARG_NAME] = own(t->name);
	if (total && mult > 16) sayf(T_x_super);
	else if (total && mult < 16) sayf(T_x_weak);
	if (did && t->good) sayf(t->good);
	if (!did) sayf(ok ? T_x_no_effect : t->bad);
	if (start && u->m->status == start)
	{
		if (start == ST_CHARGING) give(u, ST_CHARGEDUP), u->m->status = ST_CHARGEDUP;
		else if (start == ST_CHARGEDUP) set_status(u, ST_EXHAUSTED);
		else if (start == ST_EXHAUSTED) set_status(u, 0);
	}
	hud(0); hud(1);
	hold_on(d); hold_on(u);
}

static u16 ready(Side *s, u16 k)
{
	u16 t = s->m->moves[k];
	if (!t || s->cool[k]) return 0;
	u16 f = tech_table[t].flags;
	if ((f & 2) && s->m->status != ST_NODDINGOFF) return 0;
	if ((f & 4) && (s->m->status == ST_GRABBED || s->m->status == ST_STUCK)) return 0;
	return 1;
}

static u16 fallback(Side *s)
{
	for (const u16 *p = mon_table[s->m->id].moves; *p != 0xFFFF; p += 2) if (p[0] >> 8 == 1) return p[1];
	return TECH_STRUGGLE;
}

static u16 random_move(Side *s, s16 *slot)
{
	u16 n = 0, r = 0; *slot = -1;
	for (u16 k = 0; k < 4; k++) if (ready(s, k) && !rnd(++n)) { r = s->m->moves[k]; *slot = k; }
	return n ? r : fallback(s);
}

static void act(Side *u, Side *d, u16 tech, s16 slot)
{
	u16 st = u->m->status;
	if (!u->m->hp || !d->m->hp) return;
	name_args(u, u);
	if (u->away) { if (u->land) { use(u, d, u->land, 1); u->land = 0; } return; }
	if (st == ST_NODDINGOFF)
	{
		if (tech_table[tech].flags & 2) goto go;
		sayf(T_combat_state_dozing_get);
		if (u->turns > 1 && (rnd(2) || u->turns > 5)) { set_status(u, 0); sayf(T_combat_state_dozing_end); }
		return;
	}
	if (st == ST_FLINCHING && rnd(2)) { sayf(T_combat_state_flinching_get); set_status(u, 0); return; }
	if (st == ST_WILD && !rnd(4)) { hurt(u, u->m->stat[S_HP] / 8); sayf(T_combat_state_wild_end); bars_move(); return; }
	if (st == ST_CHARMED && rnd(2) && (tech_table[tech].target & 2)) { txt_arg[ARG_USER] = mon_name(u->m); sayf(T_combat_state_charmed_miss); return; }
	if (st == ST_CONFUSED && rnd(2)) { txt_arg[ARG_NAME] = own(tech_table[tech].name); sayf(T_combat_state_confused_tech); tech = random_move(u, &slot); }
go:
	if (slot >= 0) u->cool[slot] = tech_table[tech].recharge + 1;
	use(u, d, tech, 0);
}

// ---- menus of the battle ---------------------------------------------------------------------------------------------
static u16 cursor(u16 c)                        // two columns, two rows
{
	if (pad_new & BUTTON_LEFT) c &= 2;
	if (pad_new & BUTTON_RIGHT) c |= 1;
	if (pad_new & BUTTON_UP) c &= 1;
	if (pad_new & BUTTON_DOWN) c |= 2;
	return c;
}

static s16 pick_move(void)
{
	static u16 cur;
	Side *s = &sd[0]; Mon *m = s->m;
	if (!m->moves[cur]) cur = 0;
	u16 redraw = 1;
	while (1)
	{
		ui_state = UI_MOVES;
		if (redraw)
		{
			redraw = 0;
			win_box(0, 21, 40, 7);
			for (u16 k = 0; k < 4; k++) if (m->moves[k])
			{
				win_text(2 + (k & 1) * 19, 22 + (k >> 1) * 2, own(tech_table[m->moves[k]].name));
				if (k == cur) win_put(1 + (k & 1) * 19, 22 + (k >> 1) * 2, (UI_ATTR | T_FONT) + CH_CURSOR - 32);
			}
			const TechDef *t = &tech_table[m->moves[cur]];
			win_text(1, 26, own(element_names[t->type[0]]));
			if (t->type[1]) { win_text(11, 26, own(element_names[t->type[1]])); }
			if (ready(s, cur)) { win_text(20, 26, own(T_x_power)); win_num(26, 26, t->power * 5 / 10, 3); win_text(31, 26, own(T_x_wait)); win_num(36, 26, t->recharge, 2); }
			else { char b[8]; put_num(b, s->cool[cur]); txt_arg[ARG_AMOUNT] = b; win_text(17, 26, fmt(T_x_recharge)); }
		}
		bframe();
		ui_state = UI_NONE;
		u16 o = cur;
		cur = cursor(cur);
		if (!m->moves[cur]) cur = o;
		if (o != cur) { redraw = 1; sfx(SFX_MOVE); }
		if (pad_new & BUTTON_B) { sfx(SFX_BACK); return -1; }
		if (pad_new & (BUTTON_A | BUTTON_C))
		{
			if (ready(s, cur)) { sfx(SFX_OK); return cur; }
			sfx(SFX_BUMP);
			u16 any = 0; for (u16 k = 0; k < 4; k++) any |= ready(s, k);
			if (!any) return 4;             // nothing is ready: the technique of last resort
		}
	}
}

static u16 main_menu(void)
{
	static u16 cur;
	static const u16 t[4] = {T_x_fight, T_x_bag, T_x_party, T_x_run};
	u16 redraw = 1;
	cur = 0;
	while (1)
	{
		ui_state = UI_BATTLE;
		if (redraw)
		{
			redraw = 0;
			win_box(0, 21, 22, 7); win_box(22, 21, 18, 7);
			txt_arg[ARG_NAME] = mon_name(sd[0].m);
			win_text(1, 23, own(T_x_what_will)); win_text(1, 25, mon_name(sd[0].m)); 
			for (u16 k = 0; k < 4; k++) { win_text(24 + (k & 1) * 8, 23 + (k >> 1) * 2, own(t[k])); if (k == cur) win_put(23 + (k & 1) * 8, 23 + (k >> 1) * 2, (UI_ATTR | T_FONT) + CH_CURSOR - 32); }
		}
		bframe();
		ui_state = UI_NONE;
		u16 o = cur;
		cur = cursor(cur);
		if (o != cur) { redraw = 1; sfx(SFX_MOVE); }
		if (pad_new & (BUTTON_A | BUTTON_C)) { sfx(SFX_OK); return cur; }
	}
}

static void scene_load(void)
{
	const SceneDef *c = &scene_table[g.env];
	DMA_doVRamFill(VA, 0x1000, 0, 1); VDP_waitDMACompletion(); VDP_setAutoInc(2);
	for (u16 y = 0; y < 21; y++) { DMA_queueDma(DMA_VRAM, (void *)(c->map + y * 40), VB + y * 128, 40, 2); if ((y & 7) == 7) frame(); }
	pal_set(1, c->pal, 15); pal_goal[0] = 0;
}

static void scene_tiles(void)
{
	const SceneDef *c = &scene_table[g.env];
	for (u16 i = 0; i * 200 < c->n; i++) { lz4w_unpack(c->tiles[i], scratch); tiles_load(T_SCENE + i * 200, scratch, min_(200, c->n - i * 200)); }
}

static void bars_make(void)
{
	static const u8 col[4] = {GREEN_, YELLOW_, RED_, BLUE_};
	u32 *t = (u32 *)scratch;
	for (u16 c = 0; c < 4; c++) for (u16 n = 0; n <= 8; n++)
	{
		u32 r = 0;
		for (u16 i = 0; i < 8; i++) r = r << 4 | (i < n ? col[c] : GREY_);
		*t++ = 0xBBBBBBBB; *t++ = 0xEEEEEEEE; for (u16 i = 0; i < 4; i++) *t++ = r; *t++ = 0xEEEEEEEE; *t++ = 0xBBBBBBBB;
	}
	tiles_load(T_BAR, scratch, 36);
}

static void screen_on(void)                     // (re)builds the whole battle screen
{
	static const u16 gy[2] = {0x080, 0x0AE};
	s16 z[2] = {0, 0};
	DMA_doDma(DMA_VRAM, z, VH, 2, 2); DMA_doDma(DMA_VSRAM, z, 0, 2, 2);
	sprites_begin(); sprites_end();
	win_box(0, 21, 40, 7);
	window_rows(-7);
	scene_load(); scene_tiles();
	bars_make();
	for (u16 i = 49; i < 57; i++) pal_goal[i] = 0;
	pal_set(57, gy, 2); pal_set(59, ui_pal, 5);
}

void battle_redraw(void)
{
	u16 a = sd[0].show, b = sd[1].show;
	sd[0].show = sd[1].show = 0;
	screen_on();
	if (a) { load_mon(0); hud(0); }
	load_mon(1); hud(1);
	sd[0].show = a; sd[1].show = b;
	draw();
	fade_in(12);
}

// ---- capture ---------------------------------------------------------------------------------------------------------
static u16 throw_ball(u16 item)
{
	const ItemDef *it = &item_table[item];
	Side *s = &sd[1]; Mon *m = s->m;
	const MonDef *d = &mon_table[m->id];
	u32 pct = it->a;
	u16 k = it->b;
	if (k && k < 20) pct = s->type[0] == k || s->type[1] == k ? 150 : 20;
	else if (k >= 20 && k < 23) pct = m->gender == k - 20 ? 100 : 20;
	else if (k == 30) pct = rnd(201);
	else if (k == 31) pct = is_day() ? 150 : 20;
	else if (k == 32) pct = !is_day() ? 150 : 20;
	else if (k == 33) pct = min_(140, 100 + stat(s, S_ARMOUR) / 5);
	else if (k == 35 || k == 36) pct = (sd[0].type[0] == s->type[0] && sd[0].type[1] == s->type[1]) == (k == 35) ? 140 : 30;
	if (m->status && status_table[m->status].kind == 2) pct = pct * 12 / 10;
	u32 hp = m->stat[S_HP];
	u32 c = (3 * hp - 2 * m->hp) * d->catch_rate / 3 * pct / hp;            // hundredths
	u32 shake = 65535;
	if (c < 10000) { u32 r = root(c * 429496UL); shake = root(r << 16); shake = shake * (d->lower + rnd(d->upper - d->lower + 1)) / 100; }
	if (!(k == 34)) item_add(item, -1);
	txt_arg[ARG_USER] = g.name; txt_arg[ARG_NAME] = own(it->name);
	sayf(T_combat_used_x);
	// the ball: the first picture of the item itself
	tiles_load(T_ANIM, item_tiles[item - 1], 9);
	pal_set(49, item_pal[item - 1], 8); pal_show();
	s16 x = 90 * 16, y = 110 * 16;
	for (u16 i = 0; i < 30; i++)
	{
		x += (236 - 90) * 16 / 30; y += (70 - 110) * 16 / 30;
		draw(); s16 a = i < 15 ? i : 30 - i;
		sprites_begin(); sprite_add(x >> 4, (y >> 4) - a * 3, SPRITE_SIZE(3, 3), TILE_ATTR_FULL(PAL3, 1, 0, 0, T_ANIM));
		for (u16 q = 0; q < 2; q++) if (sd[q].show) { u16 t = sd[q].tile; for (s16 u = 0; u < 64; u += 32) for (s16 v = 0; v < 64; v += 32, t += 16) sprite_add(sd[q].x + u, sd[q].y + v, SPRITE_SIZE(4, 4), TILE_ATTR_FULL(sd[q].pal, 0, 0, 0, t)); }
		sprites_end(); frame();
	}
	sfx(SFX_BALL);
	s->show = 0;
	u16 ok = 1, n = 0;
	for (; n < 4 && ok; n++)
	{
		if (c < 10000 && rnd(65535) > shake) ok = 0;
		for (u16 i = 0; i < 32; i++)
		{
			sprites_begin(); sprite_add(236 + ((i & 8) ? (i & 4 ? 2 : -2) : 0), 70, SPRITE_SIZE(3, 3), TILE_ATTR_FULL(PAL3, 1, 0, 0, T_ANIM));
			if (sd[0].show) { u16 t = sd[0].tile; for (s16 u = 0; u < 64; u += 32) for (s16 v = 0; v < 64; v += 32, t += 16) sprite_add(sd[0].x + u, sd[0].y + v, SPRITE_SIZE(4, 4), TILE_ATTR_FULL(PAL2, 0, 0, 0, t)); }
			sprites_end(); frame();
			if (i == 8) sfx(SFX_MOVE);
		}
	}
	txt_arg[ARG_NAME] = mon_name(m);
	if (!ok) { s->show = 1; s->blink = 16; sfx(SFX_FLEE); sayf(T_combat_capturing_fail); return 0; }
	sfx(SFX_CATCH);
	sayf(T_combat_capturing_success);
	if (k == 37 && m->level < 100) { m->level++; m->exp = exp_for(m->level); mon_stats(m); }
	if (k >= 40) { m->taste_warm = k - 40; mon_stats(m); }
	if (m->status && !status_table[m->status].stays) m->status = 0;
	m->exp_mod = 1; m->money_mod = 0; m->bond = 25;
	mon_caught(m->id);
	g.vars[V_add_monster] = 0x8000 | m->iid;
	u16 r = party_add(m);
	txt_arg[ARG_NAME] = mon_name(m);
	if (r == 2) sayf(T_x_sent_box); else if (!r) sayf(T_x_box_full);
	return 1;
}

// ---- turns -----------------------------------------------------------------------------------------------------------
static void gain_all(Mon *lost)
{
	u16 n = 0;
	for (u16 i = 0; i < PARTY; i++) if ((used_mask >> i & 1) && g.party[i].id && g.party[i].hp) n++;
	if (!n) return;
	u32 e = lost->exp / lost->level * max_(1, lost->exp_mod) / n;
	for (u16 i = 0; i < PARTY; i++)
	{
		Mon *m = &g.party[i];
		if (!(used_mask >> i & 1) || !m->id || !m->hp) continue;
		static char b[14];
		put_num(b, e); txt_arg[ARG_AMOUNT] = b; txt_arg[ARG_NAME] = mon_name(m);
		u16 from = m->level, sum = 0;
		for (u16 s = 0; s < N_STATS; s++) sum += m->tp[s];
		for (u16 s = 0; s < N_STATS; s++) if (mon_table[lost->id].shape[s] > mon_table[m->id].shape[s] && m->tp[s] < 150 && sum < 300) { m->tp[s]++; sum++; }
		u16 up = mon_gain(m, e);
		if (m == sd[0].m) { sd[0].bar = m->hp; hud(0); }
		sayf(T_combat_gain_exp);
		if (up)
		{
			sfx(SFX_LEVEL);
			put_num(b, m->level); txt_arg[ARG_AMOUNT] = b; txt_arg[ARG_NAME] = mon_name(m);
			sayf(T_x_level_up);
			learn_levels(m, from);
		}
	}
}

static void drop(u16 k)                         // a monster faints
{
	Side *s = &sd[k];
	sfx(SFX_FAINT);
	for (u16 i = 0; i < 16; i++) { s->y += 3; s->h = s->h; bframe(); if (i > 8) s->show = i & 1; }
	s->show = 0;
	hud_clear(k);
	txt_arg[ARG_NAME] = mon_name(s->m);
	sayf(T_combat_fainted);
	s->m->status = 0;
	if (!k) s->m->bond = s->m->bond > 10 ? s->m->bond - 10 : 0;
}

static void leave_hurt(Side *s) { if (s->m->status == ST_HARPOONED || s->m->status == ST_SPIKY) { hurt(s, s->m->stat[S_HP] / 8); bars_move(); } }

static u16 swap_menu(u16 must)                  // 1 when somebody else was sent
{
	while (1)
	{
		fade_out(8);
		s16 i = pick_monster(0xFF, 0, 0);
		battle_redraw();
		if (i < 0) { if (must) continue; return 0; }
		Mon *m = &g.party[i];
		if (!m->hp) { sayf(T_combat_replacement_is_fainted); continue; }
		if (m == sd[0].m) { txt_arg[ARG_NAME] = mon_name(m); sayf(T_combat_isactive); if (must) continue; return 0; }
		if (sd[0].m->hp) { leave_hurt(&sd[0]); if (sd[0].m->status && !status_table[sd[0].m->status].stays) sd[0].m->status = 0; }
		sd[0].show = 0;
		txt_arg[ARG_NAME] = mon_name(m);
		sayf(T_combat_call_tuxemon);
		enter(0, m);
		return 1;
	}
}

static u16 check(void)                          // after every action: who is still standing
{
	if (!sd[1].m->hp)
	{
		Mon *l = sd[1].m;
		drop(1);
		gain_all(l);
		prize += (u32)l->level * l->money_mod;
		Mon *n = NULL;
		for (u16 i = 0; i < PARTY && !n; i++) if (foe[i].id && foe[i].hp) n = &foe[i];
		if (!n) { result = R_WON; if (!sd[0].m->hp) drop(0); return 1; }
		if (!sd[0].m->hp) { drop(0); if (!party_alive()) { result = R_LOST; return 1; } swap_menu(1); }
		txt_arg[ARG_USER] = own(npc_table[foe_npc].name); txt_arg[ARG_TARGET] = mon_name(n);
		sayf(T_combat_swap);
		enter(1, n);
		return 1;
	}
	if (!sd[0].m->hp)
	{
		drop(0);
		if (!party_alive()) { result = R_LOST; return 1; }
		swap_menu(1);
		return 1;
	}
	return 0;
}

extern u16 bag_battle(u16 *who);                // menu.c: the item to use, or 0
extern u16 item_use_on(u16 item, Mon *m, u16 in_battle);

static void player_turn(u16 *kind, u16 *arg)    // 0 technique, 1 nothing left to do, 2 runs
{
	while (1)
	{
		if (sd[0].away) { *kind = 0; *arg = 0; return; }
		switch (main_menu())
		{
		case 0: { s16 k = pick_move(); if (k < 0) continue; *kind = 0; *arg = k; return; }
		case 1: {
			u16 who = 0;
			fade_out(8);
			u16 it = bag_battle(&who);
			battle_redraw();
			if (!it) continue;
			const ItemDef *d = &item_table[it];
			if (d->fx == FX_CAPTURE)
			{
				if (!wild || mon_table[sd[1].m->id].threat) { sayf(T_x_cannot_use); continue; }
				if (throw_ball(it)) result = R_WON;
				*kind = 1; return;
			}
			if (d->fx == FX_STATCHANGE) { item_add(it, -1); txt_arg[ARG_USER] = g.name; txt_arg[ARG_NAME] = own(d->name); sayf(T_combat_used_x); change_stage(&sd[0], d->a, d->b); *kind = 1; return; }
			Mon *m = &g.party[who];
			if (m == sd[0].m && m->status == ST_LOCKDOWN) { txt_arg[ARG_TARGET] = mon_name(m); sayf(T_combat_state_lockdown_item); continue; }
			txt_arg[ARG_USER] = g.name; txt_arg[ARG_NAME] = own(d->name); txt_arg[ARG_TARGET] = mon_name(m);
			if (!item_use_on(it, m, 1)) { sayf(T_x_cannot_use); continue; }
			sayf(T_combat_used_x_on_y); sfx(SFX_HEAL);
			bars_move(); hud(0);
			if (m == sd[0].m && m->status == ST_CHARGING) set_status(&sd[0], ST_CHARGEDUP);
			*kind = 1; return; }
		case 2:
			if (sd[0].m->status == ST_GRABBED || sd[0].m->status == ST_STUCK) { txt_arg[ARG_TARGET] = mon_name(sd[0].m); txt_arg[ARG_STATUS] = own(status_table[sd[0].m->status].name); sayf(T_combat_player_swap_status); continue; }
			if (swap_menu(0)) { *kind = 1; return; }
			continue;
		case 3: {
			if (!wild) { sayf(T_x_no_run); continue; }
			s16 p = 40 + 15 * ((s16)runs + sd[0].m->level - sd[1].m->level);
			runs++;
			if (rnd(100) < (u16)max_(0, p)) { sfx(SFX_FLEE); sayf(T_combat_player_run); result = R_RAN; } else sayf(T_combat_cannot_run_away);
			*kind = 1; return; }
		}
	}
}

static u32 speed_of(Side *s, u16 t)
{
	u32 v = (u32)stat(s, S_SPEED) * (4 + tech_table[t].speed - 3) / 4;
	return (tech_table[t].damage ? 0 : 100000) + max_(v, 1) * 100 + stat(s, S_DODGE) + rnd(2);
}

u16 battle(u16 npc, u16 mode)
{
	in_battle_now = 1;
	wild = !npc; foe_npc = npc; runs = 0; result = 0; turn = 0; prize = 0; used_mask = 0;
	memset(sd, 0, sizeof sd); sd[1].team = 1;
	rnd_seed();
	music(TUNE_BATTLE);                            // battle song
	for (u16 i = 0; i < 4; i++) { for (u16 k = 1; k < 64; k++) pal_now[k] = (i & 1) ? pal_goal[k] : 0xEEE; pal_touch(); wait_frames(4); }
	world_hide();
	screen_on();
	// the trainers
	static char who[24];
	format(who, TEXT(npc_table[npc].name));
	Mon *first = g.party;
	while (first < g.party + PARTY - 1 && !(first->id && first->hp)) first++;
	const PicDef *b = &back_table[g.look];
	lz4w_unpack(b->tiles, scratch);
	tiles_load(T_OWN, scratch, 96);
	pal_set(33, b->pal, 15);
	Side *p = &sd[0], *f = &sd[1];
	p->tile = T_OWN; p->w = 64; p->h = 96; p->x = 46; p->y = 72; p->pal = PAL2; p->show = 1;
	if (wild) { f->m = &foe[0]; load_mon(1); }
	else
	{
		const PicDef *t = &trainer_table[npc_table[npc].sheet];
		lz4w_unpack(t->tiles, scratch);
		tiles_load(T_FOE, scratch, 64);
		pal_set(17, t->pal, 15);
		f->tile = T_FOE; f->w = f->h = 64; f->x = 216; f->y = 34; f->pal = PAL1;
	}
	f->show = 1;
	s16 fx = f->x; f->x = fx + 120; p->x = 46 - 120;
	draw();
	fade_in(16);
	for (u16 i = 0; i < 30; i++) { f->x -= 4; p->x += 4; bframe(); }
	if (wild) { mon_seen(foe[0].id); f->m = &foe[0]; f->bar = foe[0].hp; memcpy(f->type, mon_table[foe[0].id].type, 2); hud(1); cry(foe[0].id); txt_arg[ARG_NAME] = mon_name(&foe[0]); sayf(T_combat_wild_appeared); }
	else
	{
		txt_arg[ARG_NAME] = who; sayf(T_combat_trainer_appeared);
		for (u16 i = 0; i < 24; i++) { f->x += 5; bframe(); }
		txt_arg[ARG_USER] = who; txt_arg[ARG_TARGET] = mon_name(&foe[0]); sayf(T_combat_swap);
		enter(1, &foe[0]);
	}
	for (u16 i = 0; i < 24; i++) { p->x -= 5; bframe(); }
	p->show = 0;
	txt_arg[ARG_NAME] = mon_name(first); sayf(T_combat_call_tuxemon);
	enter(0, first);

	while (!result)
	{
		u16 kind = 0, arg = 0;
		turn++;
		for (u16 k = 0; k < 2; k++) { sd[k].hit_by = 0; for (u16 i = 0; i < 4; i++) if (sd[k].cool[i]) sd[k].cool[i]--; }
		player_turn(&kind, &arg);
		if (result) break;
		s16 fs; u16 ft = random_move(&sd[1], &fs), pt = 0; s16 ps = -1;
		if (kind == 0) { if (arg < 4) { ps = arg; pt = sd[0].m->moves[arg]; } else pt = fallback(&sd[0]); if (!pt) pt = fallback(&sd[0]), ps = -1; }
		Mon *a = sd[0].m, *o = sd[1].m;
		u16 over = 0;
		if (kind == 0 && speed_of(&sd[0], pt) >= speed_of(&sd[1], ft))
		{
			act(&sd[0], &sd[1], pt, ps); over = check();
			if (!over) { act(&sd[1], &sd[0], ft, fs); over = check(); }
		}
		else
		{
			act(&sd[1], &sd[0], ft, fs); over = check();
			if (!over && kind == 0 && sd[0].m == a) { act(&sd[0], &sd[1], pt, ps); over = check(); }
		}
		if (result) break;
		for (u16 k = 0; k < 2 && !over; k++)            // delayed techniques, then the statuses
		{
			Side *s = &sd[k];
			if (s->later && !s->later_n--) { u16 t = s->later; s->later = 0; if (s->m->hp && sd[!k].m->hp) { use(s, &sd[!k], t, 1); over = check(); } }
		}
		if (over || result || sd[0].m != a || sd[1].m != o) continue;
		end_status(&sd[0], &sd[1]); end_status(&sd[1], &sd[0]);
		hold_on(&sd[0]); hold_on(&sd[1]);
		bars_move();
		check();
	}

	if (result == R_WON)
	{
		for (u16 i = 0; i < PARTY; i++) if ((used_mask >> i & 1) && g.party[i].hp && g.party[i].bond < 98) g.party[i].bond += 3;
		if (!wild)
		{
			music(TUNE_VICTORY);
			static char m[14];
			m[0] = '$'; put_num(m + 1, prize); txt_arg[ARG_AMOUNT] = m; txt_arg[ARG_NAME] = g.name;
			g.money = min_(999999, g.money + prize);
			sayf(prize ? T_combat_victory_trainer : T_combat_victory);
		}
	}
	else if (result == R_LOST) { music(TUNE_DEFEAT); txt_arg[ARG_NAME] = g.name; sayf(T_combat_defeat); }
	g.outcome[npc] = result;
	if (result == R_WON && g.wins[npc] < 255) g.wins[npc]++;
	clean_party();
	party_status();
	fade_out(16);
	sd[0].show = sd[1].show = 0;
	screen_end();
	if (result != R_LOST) for (u16 i = 0; i < PARTY; i++) if (g.party[i].id && g.party[i].hp) { u16 to = mon_evolves(&g.party[i], 0); if (to) evolve_show(&g.party[i], to); }
	music(g.song);
	pressed_a = 0;
	in_battle_now = 0;
	return result;
}
