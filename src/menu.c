// Full screen menus: party, bag, shops, storage, Tuxepedia, trainer card, and the pictures of the story.
#include "game.h"

#define T_ICONS 800                             // six icons of 9 tiles, or one picture
#define T_PIC 860
#define T_BAR 1056
#define PUT_CURSOR(x, y, on) win_put(x, y, (on) ? (UI_ATTR | T_FONT) + CH_CURSOR - 32 : UI_ATTR | (T_SOLID + WHITE_ - 1))
extern void learn_levels(Mon *m, u16 from);
static u16 in_battle;

static const char *tx(u16 t) { static char b[6][40]; static u16 i; char q[300]; if (++i > 5) i = 0; format(q, TEXT(t)); strncpy(b[i], q, 38); b[i][38] = 0; return b[i]; }

static u16 text_lay(u16 x, u16 y, u16 w, u16 rows, u16 gap, const char *s, u16 draw)        // returns the number of lines
{
	u16 c = 0, r = 0;
	while (*s)
	{
		u16 n = 0; while (s[n] && s[n] != ' ' && s[n] != 10) n++;
		if (c && c + n > w) { c = 0; r++; }
		if (draw && r * gap >= rows) return r;
		for (u16 i = 0; i < n && c < w; i++, c++) if (draw) win_put(x + c, y + r * gap, (UI_ATTR | T_FONT) + (u8)s[i] - 32);
		s += n;
		if (*s == 10) { c = 0; r++; s++; }
		else if (*s) { s++; c++; }
	}
	return r + 1;
}

static void text_in(u16 x, u16 y, u16 w, u16 rows, const char *s)       // wrapped text, with open lines when they fit
{
	win_clear(x, y, w, rows);
	text_lay(x, y, w, rows, text_lay(x, y, w, rows, 1, s, 0) * 2 <= rows + 1 ? 2 : 1, s, 1);
}

static void ui_colours(void)
{
	static const u16 gy[2] = {0x080, 0x0AE};
	memset(pal_goal, 0, 128);
	pal_set(32, icon_pal, 16);
	pal_set(57, gy, 2); pal_set(59, ui_pal, 5);
}

static void bars(void)
{
	static const u8 col[4] = {9, 10, RED_, BLUE_};
	u32 *t = (u32 *)scratch;
	for (u16 c = 0; c < 4; c++) for (u16 n = 0; n <= 8; n++)
	{
		u32 r = 0;
		for (u16 i = 0; i < 8; i++) r = r << 4 | (i < n ? col[c] : GREY_);
		*t++ = 0xBBBBBBBB; *t++ = 0xEEEEEEEE; for (u16 i = 0; i < 4; i++) *t++ = r; *t++ = 0xEEEEEEEE; *t++ = 0xBBBBBBBB;
	}
	tiles_load(T_BAR, scratch, 36);
}

static void bar(u16 x, u16 y, u16 tiles, u32 v, u32 max, s16 colour)
{
	u16 px = max ? (v * (tiles * 8) + max - 1) / max : 0;
	if (px > tiles * 8) px = tiles * 8;
	u16 c = colour >= 0 ? colour : px * 2 > tiles * 8 ? 0 : px * 5 > tiles * 8 ? 1 : 2;
	for (u16 i = 0; i < tiles; i++) { u16 n = min_(px, 8); px -= n; win_put(x + i, y, UI_ATTR | (T_BAR + c * 9 + n)); }
}

static void ui_begin(void)                      // the screen is already dark
{
	sprites_begin(); sprites_end();
	win_clear(0, 0, 40, 28);
	window_rows(28);
	plane_paper();
	bars();
	ui_colours();
}

void screen_begin(void) { fade_out(8); ui_begin(); ui_colours(); pal_show(); frame(); }
static u16 backdrop_on;
void screen_end(void)
{
	if (in_battle) return;
	fade_out(8);
	window_rows(0);
	backdrop_on = 0;
	map_redraw();
	fade_in(8);
}

static void icon(u16 slot, u16 x, u16 y, u16 mon)
{
	DMA_queueDma(DMA_VRAM, (void *)icon_tiles[mon - 1], (T_ICONS + slot * 9) * 32, 144, 2);
	for (u16 i = 0; i < 3; i++) for (u16 j = 0; j < 3; j++) win_put(x + i, y + j, TILE_ATTR_FULL(PAL2, 1, 0, 0, T_ICONS + slot * 9 + i * 3 + j));
}

static void picture(u16 x, u16 y, u16 mon)      // front picture as window tiles
{
	lz4w_unpack(mon_table[mon].gfx, scratch);
	tiles_load(T_PIC, scratch, 64);
	for (u16 b = 0; b < 4; b++) for (u16 i = 0; i < 4; i++) for (u16 j = 0; j < 4; j++)
		win_put(x + (b >> 1) * 4 + i, y + (b & 1) * 4 + j, TILE_ATTR_FULL(PAL1, 1, 0, 0, T_PIC + b * 16 + i * 4 + j));
	pal_set(17, mon_table[mon].pal, 15); pal_show();
}

static const char *status_of(Mon *m) { return !m->hp ? tx(T_x_fainted) : m->status ? tx(status_table[m->status].name) : tx(T_x_status_ok); }

// ---- party -----------------------------------------------------------------------------------------------------------
static void party_row(u16 i, u16 ok)
{
	Mon *m = &g.party[i];
	u16 y = 3 + i * 4;
	win_clear(1, y, 38, 3);
	if (!m->id) return;
	icon(i, 3, y, m->id);
	win_text(7, y, mon_name(m));
	win_put(20, y, (UI_ATTR | T_FONT) + (m->gender == 0 ? CH_MALE : m->gender == 1 ? CH_FEMALE : 32) - 32);
	win_text(22, y, tx(T_x_level)); win_num(24, y, m->level, 3);
	win_text(29, y, ok ? status_of(m) : "---");
	win_text(7, y + 2, tx(T_x_hp)); bar(10, y + 2, 13, m->hp, m->stat[S_HP], -1);
	win_num(24, y + 2, m->hp, 4); win_text(28, y + 2, "/"); win_num(29, y + 2, m->stat[S_HP], 4);
}

static void info(Mon *m)
{
	const MonDef *d = &mon_table[m->id];
	fade_out(8); ui_begin();
	win_box(0, 0, 40, 28);
	picture(2, 2, m->id);
	win_text(12, 2, mon_name(m)); win_text(27, 2, tx(T_x_level)); win_num(30, 2, m->level, 3);
	win_put(34, 2, (UI_ATTR | T_FONT) + (m->gender == 0 ? CH_MALE : m->gender == 1 ? CH_FEMALE : 32) - 32);
	win_text(12, 4, tx(element_names[d->type[0]])); if (d->type[1]) win_text(24, 4, tx(element_names[d->type[1]]));
	win_text(12, 6, status_of(m)); win_text(24, 6, tx(T_x_bond)); win_num(33, 6, m->bond, 3);
	win_text(12, 8, tx(taste_names[m->taste_cold])); win_text(24, 8, tx(taste_names[6 + m->taste_warm]));
	u32 a = exp_for(m->level), b = exp_for(m->level + 1);
	win_text(12, 10, "Exp"); bar(16, 10, 18, m->exp - a, b - a, 3);
	win_text(2, 12, tx(T_x_hp)); win_num(8, 12, m->hp, 4); win_text(12, 12, "/"); win_num(13, 12, m->stat[S_HP], 4);
	static const u8 o[5] = {S_ARMOUR, S_DODGE, S_MELEE, S_RANGED, S_SPEED};
	for (u16 i = 0; i < 5; i++) { win_text(2, 14 + i * 2, tx(stat_names[o[i]])); win_num(13, 14 + i * 2, m->stat[o[i]], 4); }
	for (u16 i = 0; i < 4; i++) if (m->moves[i])
	{
		const TechDef *t = &tech_table[m->moves[i]];
		win_text(20, 12 + i * 4, tx(t->name));
		win_text(21, 13 + i * 4, tx(element_names[t->type[0]])); win_text(30, 13 + i * 4, tx(T_x_power)); win_num(36, 13 + i * 4, t->power / 2, 3);
	}
	fade_in(8);
	ui_state = UI_READ;
	do frame(); while (!(pad_new & (BUTTON_A | BUTTON_B | BUTTON_C | BUTTON_START)));
	ui_state = UI_NONE;
	sfx(SFX_BACK);
	fade_out(8);
}

static u16 allowed(Mon *m, u16 filter, u16 v)
{
	switch (filter)
	{
	case 1: return m->id == v;
	case 2: return mon_table[m->id].stage == v;
	case 3: return mon_table[m->id].type[0] == v + 1 || mon_table[m->id].type[1] == v + 1;
	}
	return 1;
}

// mode 0: choose one; 1: party menu of the world
static s16 party_screen(u16 mode, u16 filter, u16 value, u16 must, const char *t)
{
	char title[40];
	strcpy(title, t);
	static u16 cur;
	s16 moving = -1;
	u16 n = party_count(), all = 1;
	if (cur >= n) cur = 0;
	while (1)
	{
		if (all)
		{
			ui_begin();
			win_box(0, 2, 40, 26);
			win_text(2, 1, title);
			for (u16 i = 0; i < n; i++) party_row(i, allowed(&g.party[i], filter, value));
			pal_show(); all = 0;
		}
		PUT_CURSOR(1, 4 + cur * 4, 1);
		if (moving >= 0) win_put(1, 4 + moving * 4, (UI_ATTR | T_FONT) + CH_STAR - 32);
		ui_state = UI_PARTY;
		frame();
		ui_state = UI_NONE;
		u16 o = cur;
		if (n && (pad_new & BUTTON_UP)) cur = cur ? cur - 1 : n - 1;
		if (n && (pad_new & BUTTON_DOWN)) cur = cur + 1 < n ? cur + 1 : 0;
		if (o != cur) { PUT_CURSOR(1, 4 + o * 4, 0); sfx(SFX_MOVE); }
		if ((pad_new & BUTTON_B) && !must) { sfx(SFX_BACK); if (moving >= 0) { PUT_CURSOR(1, 4 + moving * 4, 0); moving = -1; continue; } return -1; }
		if (!(pad_new & (BUTTON_A | BUTTON_C)) || !n) continue;
		sfx(SFX_OK);
		if (moving >= 0)
		{
			Mon t = g.party[cur]; g.party[cur] = g.party[moving]; g.party[moving] = t;
			PUT_CURSOR(1, 4 + moving * 4, 0);
			party_row(cur, 1); party_row(moving, 1); moving = -1;
			continue;
		}
		if (!mode)
		{
			if (allowed(&g.party[cur], filter, value)) return cur;
			sfx(SFX_BUMP); continue;
		}
		static const u16 m1[4] = {T_x_info, T_x_move, T_x_rename, T_x_back};
		s16 r = choose(4, m1, 22, min_(18, 3 + cur * 4), 1, 0);
		if (r == 0) { info(&g.party[cur]); all = 1; }
		if (r == 1 && n > 1) moving = cur;
		if (r == 2) { keyboard(g.party[cur].name, T_input_monster_name, mon_name(&g.party[cur])); all = 1; }
	}
}

s16 pick_monster(u16 filter, u16 value, u16 must)
{
	u16 any = 0;
	for (u16 i = 0; i < PARTY; i++) any |= g.party[i].id && allowed(&g.party[i], filter, value);
	if (!any) return -2;
	in_battle = filter == 0xFF;
	if (in_battle) filter = 0; else screen_begin();
	s16 r = party_screen(0, filter, value, must, tx(T_x_gave));
	fade_out(8);
	if (in_battle) in_battle = 0; else screen_end();
	return r;
}

// ---- items -----------------------------------------------------------------------------------------------------------
u16 item_use_on(u16 item, Mon *m, u16 battle_)          // 1 when the item did something (it is used up here)
{
	const ItemDef *d = &item_table[item];
	u16 ok = 0, hp = m->stat[S_HP];
	if (!m->id) return 0;
	switch (d->fx)
	{
	case FX_HEAL: {
		if (!m->hp || (m->hp >= hp && d->a < 0x8000) || m->status == ST_FESTERING) break;
		s16 v = d->a >= 0x8000 ? (s16)d->a : d->a & 0x4000 ? (u32)hp * (d->a & 0x3FFF) / 100 : d->a;
		m->hp = v < 0 && m->hp <= -v ? 0 : min_(hp, m->hp + v); ok = 1; break; }
	case FX_REVIVE: if (!m->hp) { m->hp = max_(1, (u32)hp * d->a / 100); m->status = 0; ok = 1; } break;
	case FX_RESTORE: if (m->hp && (m->status || item != ITEM_RESTORATION)) { if (item == ITEM_CUREALL) m->hp = hp; m->status = 0; ok = 1; } break;
	}
	if (battle_) { if (ok) item_add(item, -1); return ok; }
	switch (d->fx)
	{
	case FX_GAIN_XP: if (m->level < 100) {
		u16 from = m->level, up = mon_gain(m, d->a); ok = 1;
		txt_arg[ARG_NAME] = mon_name(m);
		if (up) { char b[8]; put_num(b, m->level); txt_arg[ARG_AMOUNT] = b; sfx(SFX_LEVEL); dialog(T_x_level_up); learn_levels(m, from); } } break;
	case FX_EVOLVE: { u16 to = mon_evolves(m, item); if (to) { item_add(item, -1); fade_out(8); evolve_show(m, to); ui_begin(); pal_show(); return 2; } break; }
	case FX_BOND: m->bond = clamp((s16)m->bond + (s16)d->a, 0, 100); ok = 1; break;
	case FX_FOOD: { s16 v = (m->taste_warm == d->a) + (m->taste_cold == d->b); v = v == 2 ? 10 : v ? 5 : (m->taste_cold == d->a) + (m->taste_warm == d->b) == 2 ? -10 : (m->taste_cold == d->a || m->taste_warm == d->b) ? -5 : 0; m->bond = clamp((s16)m->bond + v, 0, 100); ok = 1; break; }
	case FX_LEARN_TM: { u16 k; for (k = 0; k < 4; k++) if (m->moves[k] == d->a) break; if (k == 4) ok = mon_learn(m, d->a, 1); break; }
	case FX_LEARN_MM: {
		u16 t = 0, n = 0;
		if (mon_table[m->id].type[0] != d->a && mon_table[m->id].type[1] != d->a) break;
		for (u16 i = 1; i <= N_TECHS; i++) if ((tech_table[i].type[0] == d->a || tech_table[i].type[1] == d->a) && !(tech_table[i].flags & 1) && !rnd(++n)) t = i;
		if (t) ok = mon_learn(m, t, 1); break; }
	case FX_GIVE_TP: { u16 s = 0; for (u16 i = 0; i < N_STATS; i++) s += m->tp[i]; u16 v = min_(d->b, min_(150 - m->tp[d->a], 300 - min_(300, s))); if (v) { m->tp[d->a] += v; mon_stats(m); ok = 1; } break; }
	}
	if (ok && (d->flags & IF_USED_UP)) item_add(item, -1);
	return ok;
}

static u16 list[N_ITEMS + 1], n_list;
static void list_group(u16 group, u16 need)
{
	n_list = 0;
	for (u16 i = 1; i <= N_ITEMS; i++) if (g.bag[i] && item_table[i].group == group && (!need || (item_table[i].flags & need))) list[n_list++] = i;
}

static void item_card(u16 item)                 // picture and description, at the bottom
{
	win_clear(1, 20, 38, 7);
	if (!item) { frame(); return; }
	char b[300];
	tiles_load(T_ICONS, item_tiles[item - 1], 9);
	pal_set(17, item_pal[item - 1], 15); pal_show();
	for (u16 i = 0; i < 3; i++) for (u16 j = 0; j < 3; j++) win_put(2 + i, 21 + j, TILE_ATTR_FULL(PAL1, 1, 0, 0, T_ICONS + i * 3 + j));
	format(b, TEXT(item_table[item].desc));
	text_in(6, 20, 33, 7, b);
}

static u16 world_item(u16 it);

// returns the chosen item; in the world the items are used from here
static u16 bag_screen(u16 battle_, u16 *who, u16 selling)
{
	static u16 group, cur;
	static const u16 names[5] = {T_x_group0, T_x_group1, T_x_group2, T_x_group3, T_x_group4};
	u16 all = 1, top = 0, card = 1;
	while (1)
	{
		if (all)
		{
			ui_begin();
			win_box(0, 0, 40, 19); win_box(0, 19, 40, 9);
			all = 0; card = 2;
		}
		if (card)
		{
			list_group(group, battle_ ? IF_BATTLE : selling ? IF_SELL : 0);
			if (cur >= n_list) cur = n_list ? n_list - 1 : 0;
			if (cur < top) top = cur;
			if (cur > top + 7) top = cur - 7;
			win_clear(1, 1, 38, 17);
			win_text(1, 1, "<"); win_text(38, 1, ">"); win_text(4, 1, tx(names[group]));
			if (!n_list) win_text(3, 4, tx(T_x_empty));
			for (u16 i = 0; i < 8 && top + i < n_list; i++)
			{
				u16 it = list[top + i];
				win_text(3, 3 + i * 2, tx(item_table[it].name));
				win_put(32, 3 + i * 2, (UI_ATTR | T_FONT) + CH_TIMES - 32); win_num(33, 3 + i * 2, g.bag[it], 2);
				if (selling) { win_text(26, 3 + i * 2, "$"); win_num(27, 3 + i * 2, item_table[it].flags & IF_SELL ? item_table[it].cost / 2 : 0, 5); }
			}
			if (n_list) PUT_CURSOR(1, 3 + (cur - top) * 2, 1);
			item_card(n_list ? list[cur] : 0);
			pal_show();
			card = 0;
		}
		ui_state = UI_BAG;
		frame();
		ui_state = UI_NONE;
		if (pad_new & (BUTTON_LEFT | BUTTON_RIGHT)) { group = (group + ((pad_new & BUTTON_LEFT) ? 4 : 1)) % 5; cur = top = 0; card = 1; sfx(SFX_MOVE); }
		if (n_list && (pad_new & BUTTON_UP)) { cur = cur ? cur - 1 : n_list - 1; card = 1; sfx(SFX_MOVE); }
		if (n_list && (pad_new & BUTTON_DOWN)) { cur = cur + 1 < n_list ? cur + 1 : 0; card = 1; sfx(SFX_MOVE); }
		if (pad_new & (BUTTON_B | BUTTON_START)) { sfx(SFX_BACK); fade_out(8); return 0; }
		if (!(pad_new & (BUTTON_A | BUTTON_C)) || !n_list) continue;
		u16 it = list[cur];
		const ItemDef *d = &item_table[it];
		sfx(SFX_OK);
		if (selling) return it;
		if (battle_)
		{
			if (d->fx == FX_HEAL || d->fx == FX_REVIVE || d->fx == FX_RESTORE) { s16 i = party_screen(0, 0, 0, 0, tx(T_x_gave)); if (i < 0) { all = 1; continue; } *who = i; }
			fade_out(8);
			return it;
		}
		static const u16 m1[3] = {T_x_use, T_x_toss, T_x_back};
		s16 r = choose(d->group == 4 ? 1 : 3, m1, 24, 3, 1, 0);
		if (r == 1) { item_add(it, -1); card = 1; continue; }
		if (r) continue;
		if (d->fx == FX_REPEL || d->fx == FX_TELEPORT || d->fx == FX_REMOVE || d->fx == FX_FISHING)
		{
			u16 w = world_item(it);
			if (w == 2) { fade_out(8); return it; }
			if (!w) { sfx(SFX_BUMP); dialog(T_x_cannot_use); }
			window_rows(28); all = 1; continue;
		}
		if (!(d->flags & IF_WORLD) || !d->fx || d->fx == FX_CAPTURE || !party_count()) { sfx(SFX_BUMP); dialog(T_x_cannot_use); window_rows(28); all = 1; continue; }
		s16 i = party_screen(0, 0, 0, 0, tx(T_x_gave));
		if (i >= 0)
		{
			Mon *m = &g.party[i];
			txt_arg[ARG_NAME] = mon_name(m);
			u16 u = item_use_on(it, m, 0);
			if (!u) { sfx(SFX_BUMP); dialog(T_x_cannot_use); }
			else if (u == 1 && (d->fx == FX_HEAL || d->fx == FX_REVIVE || d->fx == FX_RESTORE || d->fx == FX_BOND || d->fx == FX_FOOD || d->fx == FX_GIVE_TP)) { sfx(SFX_HEAL); party_row(i, 1); txt_arg[ARG_NAME] = mon_name(m); dialog(T_x_recovered); }
			window_rows(28);
		}
		all = 1;
	}
}

u16 bag_battle(u16 *who) { in_battle = 1; u16 r = bag_screen(1, who, 0); in_battle = 0; return r; }

u16 boulder_smash(void)                          // the only obstacle of the campaign; 1 when the player faces it
{
	Char *c = char_find(NPC_SPYDER_BOULDER);
	if (!c || c->x != (s16)faces_x || c->y != (s16)faces_y) return 0;
	char_remove(NPC_SPYDER_BOULDER);
	g.vars[V_spyder_boulder] = STR_remove_entity;
	sfx(SFX_HIT);
	return 1;
}

static u16 world_item(u16 it)                   // 1 used, 2 used and back to the world
{
	const ItemDef *d = &item_table[it];
	switch (d->fx)
	{
	case FX_REPEL: g.repel = d->a; item_add(it, -1); dialog(T_x_repelled); return 1;
	case FX_TELEPORT:
		if (controls_locked) return 0;
		item_add(it, -1); tp_on = 1; tp_map = g.faint_map; tp_x = g.faint_x; tp_y = g.faint_y; tp_dir = 1; return 2;
	case FX_REMOVE: return it == ITEM_SLEDGEHAMMER && boulder_smash() ? 2 : 0;
	}
	return 0;
}

// ---- shops -----------------------------------------------------------------------------------------------------------
static s16 how_many(u16 max, u32 price)
{
	u16 n = 1, dr = 1;
	win_box(20, 8, 19, 7);
	while (1)
	{
		if (dr) { win_text(21, 9, tx(T_x_how_many)); win_num(24, 11, n, 2); win_text(27, 11, "$"); win_num(28, 11, price * n, 6); dr = 0; }
		frame();
		u16 o = n;
		if (pad_new & BUTTON_UP) n = n < max ? n + 1 : 1;
		if (pad_new & BUTTON_DOWN) n = n > 1 ? n - 1 : max;
		if (pad_new & BUTTON_RIGHT) n = min_(max, n + 10);
		if (pad_new & BUTTON_LEFT) n = n > 10 ? n - 10 : 1;
		if (n != o) { dr = 1; sfx(SFX_MOVE); }
		if (pad_new & (BUTTON_A | BUTTON_C)) { sfx(SFX_OK); return n; }
		if (pad_new & BUTTON_B) { sfx(SFX_BACK); return 0; }
	}
}

static void buy(const u16 *s, u16 mons)
{
	u16 it[40], price[40], lv[40], n = 0, cur = 0, top = 0, all = 1, card = 1;
	if (mons) { while (*s) s += 3; s++; for (; *s && n < 40; s += 3) { it[n] = s[0]; price[n] = s[1]; lv[n++] = s[2]; } }
	else for (; *s && n < 40; s += 3) if (!s[2] || (s[2] == 1) == (is_day() != 0)) { it[n] = s[0]; price[n++] = s[1]; }
	if (!n) return;
	while (1)
	{
		if (all) { ui_begin(); win_box(0, 0, 40, 19); win_box(0, 19, 40, 9); all = 0; card = 1; }
		if (card)
		{
			if (cur < top) top = cur;
			if (cur > top + 7) top = cur - 7;
			win_clear(1, 1, 38, 17);
			win_text(3, 1, tx(T_x_money)); win_text(12, 1, "$"); win_num(13, 1, g.money, 6);
			for (u16 i = 0; i < 8 && top + i < n; i++)
			{
				u16 k = top + i;
				win_text(3, 3 + i * 2, tx(mons ? mon_table[it[k]].name : item_table[it[k]].name));
				if (mons) { win_text(22, 3 + i * 2, tx(T_x_level)); win_num(24, 3 + i * 2, lv[k], 3); }
				win_text(31, 3 + i * 2, "$"); win_num(32, 3 + i * 2, price[k], 6);
			}
			PUT_CURSOR(1, 3 + (cur - top) * 2, 1);
			if (mons) { icon(0, 2, 21, it[cur]); char b[300]; format(b, TEXT(mon_table[it[cur]].desc)); text_in(6, 20, 33, 7, b); }
			else { item_card(it[cur]); win_text(20, 1, tx(T_x_have)); win_num(30, 1, g.bag[it[cur]], 2); }
			pal_show(); card = 0;
		}
		ui_state = UI_SHOP;
		frame();
		ui_state = UI_NONE;
		if (pad_new & BUTTON_UP) { cur = cur ? cur - 1 : n - 1; card = 1; sfx(SFX_MOVE); }
		if (pad_new & BUTTON_DOWN) { cur = cur + 1 < n ? cur + 1 : 0; card = 1; sfx(SFX_MOVE); }
		if (pad_new & BUTTON_B) { sfx(SFX_BACK); return; }
		if (!(pad_new & (BUTTON_A | BUTTON_C))) continue;
		if (g.money < price[cur]) { sfx(SFX_BUMP); dialog(T_x_no_money); window_rows(28); all = 1; continue; }
		if (mons)
		{
			Mon m; mon_make(&m, it[cur], lv[cur]); m.bond = 20;
			if (party_add(&m)) { g.money -= price[cur]; mon_caught(it[cur]); sfx(SFX_COIN); dialog(T_x_bought); } else dialog(T_x_box_full);
			window_rows(28); all = 1;
		}
		else
		{
			u16 max = min_(99 - g.bag[it[cur]], price[cur] ? g.money / price[cur] : 99);
			if (!max) { sfx(SFX_BUMP); continue; }
			s16 q = how_many(max, price[cur]);
			if (q > 0) { item_add(it[cur], q); g.money -= (u32)price[cur] * q; sfx(SFX_COIN); }
			all = 1;
		}
	}
}

void shop_open(u16 shop, u16 kind)
{
	screen_begin();
	const u16 *s = shop_table[shop];
	if (kind) buy(s, kind == 2);
	else while (1)
	{
		static const u16 m1[3] = {T_x_buy, T_x_sell, T_x_back};
		win_clear(0, 0, 40, 28);
		s16 r = choose(3, m1, 14, 9, 1, 0);
		if (r < 0 || r == 2) break;
		if (!r) buy(s, 0);
		else
		{
			u16 it;
			while ((it = bag_screen(0, NULL, 1)))
			{
				const ItemDef *d = &item_table[it];
				if (!(d->flags & IF_SELL)) { sfx(SFX_BUMP); continue; }
				s16 q = how_many(g.bag[it], d->cost / 2);
				if (q > 0) { item_add(it, -q); g.money = min_(999999, g.money + (u32)(d->cost / 2) * q); sfx(SFX_COIN); }
			}
			ui_begin(); pal_show();
		}
	}
	screen_end();
	pressed_a = 0;
}

// ---- storage ---------------------------------------------------------------------------------------------------------
static s16 box_list(Mon *b, u16 n, const char *t)
{
	char title[40];
	strcpy(title, t);
	u16 cur = 0, top = 0, dr = 1;
	if (!n) return -1;
	ui_begin();
	while (1)
	{
		if (dr)
		{
			if (cur < top) top = cur;
			if (cur > top + 11) top = cur - 11;
			win_box(0, 2, 40, 26); win_clear(0, 0, 40, 2); win_text(2, 1, title);
			for (u16 i = 0; i < 12 && top + i < n; i++)
			{
				Mon *m = &b[top + i];
				win_text(3, 3 + i * 2, mon_name(m)); win_text(18, 3 + i * 2, tx(T_x_level)); win_num(20, 3 + i * 2, m->level, 3);
			}
			PUT_CURSOR(1, 3 + (cur - top) * 2, 1);
			picture(28, 4, b[cur].id);
			win_text(27, 13, tx(element_names[mon_table[b[cur].id].type[0]]));
			dr = 0;
		}
		frame();
		if (pad_new & BUTTON_UP) { cur = cur ? cur - 1 : n - 1; dr = 1; sfx(SFX_MOVE); }
		if (pad_new & BUTTON_DOWN) { cur = cur + 1 < n ? cur + 1 : 0; dr = 1; sfx(SFX_MOVE); }
		if (pad_new & BUTTON_B) { sfx(SFX_BACK); return -1; }
		if (pad_new & (BUTTON_A | BUTTON_C)) { sfx(SFX_OK); return cur; }
	}
}

void pc_open(void)
{
	static const u16 m1[5] = {T_x_withdraw, T_x_deposit, T_x_release, T_x_save, T_x_pc_bye};
	screen_begin();
	while (1)
	{
		win_clear(0, 0, 40, 28);
		window_rows(28);
		s16 r = choose(5, m1, 8, 7, 1, 0);
		if (r < 0 || r == 4) break;
		if (r == 3) { dialog(game_save() ? T_x_saved : T_x_save_fail); continue; }
		if (r == 0 || r == 2)
		{
			if (!g.n_box) { dialog(T_x_empty); continue; }
			s16 i = box_list(g.box, g.n_box, tx(m1[r]));
			if (i < 0) continue;
			if (r == 0)
			{
				if (party_count() == PARTY) { dialog(T_x_party_full); continue; }
				Mon m = g.box[i]; party_add(&m);
			}
			else
			{
				txt_arg[ARG_NAME] = mon_name(&g.box[i]);
				dialog(T_x_release_ask); window_rows(28);
				if (!choose_yes()) continue;
				dialog(T_x_released);
			}
			for (g.n_box--; (u16)i < g.n_box; i++) g.box[i] = g.box[i + 1];
		}
		else
		{
			if (party_count() < 2) { dialog(T_x_last_one); continue; }
			if (g.n_box >= BOX) { dialog(T_x_box_full); continue; }
			s16 i = party_screen(0, 0, 0, 0, tx(T_x_deposit));
			if (i >= 0)
			{
				Mon m = g.party[i];
				if (m.hp && party_alive() < 2) { dialog(T_x_last_one); continue; }
				mon_heal(&m); g.box[g.n_box++] = m; party_remove(&g.party[i]);
			}
		}
	}
	screen_end();
}

void daycare_open(void)                         // one experience point for every step
{
	static const u16 m1[3] = {T_x_daycare_in, T_x_daycare_out, T_x_back};
	screen_begin();
	while (1)
	{
		win_clear(0, 0, 40, 28); window_rows(28);
		s16 r = choose(3, m1, 8, 8, 1, 0);
		if (r < 0 || r == 2) break;
		u16 n = !!g.daycare[0].id + !!g.daycare[1].id;
		if (r == 0)
		{
			if (n == 2) { dialog(T_x_daycare_full); continue; }
			if (party_count() < 2) { dialog(T_x_last_one); continue; }
			s16 i = party_screen(0, 0, 0, 0, tx(T_x_daycare_in));
			if (i < 0) continue;
			if (g.party[i].hp && party_alive() < 2) { dialog(T_x_last_one); continue; }
			if (!n) g.daycare_steps = g.steps;
			g.daycare[n] = g.party[i]; party_remove(&g.party[i]);
		}
		else
		{
			if (!n) { dialog(T_x_empty); continue; }
			s16 i = box_list(g.daycare, n, tx(T_x_daycare_out));
			if (i < 0) continue;
			Mon m = g.daycare[i];
			u16 up = mon_gain(&m, (u16)(g.steps - g.daycare_steps));
			char b[8]; put_num(b, up); txt_arg[ARG_AMOUNT] = b; txt_arg[ARG_NAME] = mon_name(&m);
			dialog(T_x_daycare_grown); window_rows(28);
			if (!choose_yes()) continue;
			if (!party_add(&m)) { dialog(T_x_box_full); continue; }
			if (!i) g.daycare[0] = g.daycare[1];
			g.daycare[1].id = 0;
		}
	}
	screen_end();
}

// ---- Tuxepedia -------------------------------------------------------------------------------------------------------
void journal_show(u16 id)
{
	const MonDef *d = &mon_table[id];
	char b[300];
	mon_seen(id);
	ui_begin();
	win_box(0, 0, 40, 28);
	picture(2, 2, id);
	win_text(13, 2, tx(d->name)); win_text(13, 4, "No."); win_num(16, 4, id, 4);
	win_text(13, 6, tx(element_names[d->type[0]])); if (d->type[1]) win_text(24, 6, tx(element_names[d->type[1]]));
	if (d->species) win_text(13, 8, tx(d->species));
	win_text(2, 11, tx(T_x_height)); win_num(10, 11, d->height, 5); win_text(16, 11, "cm");
	win_text(21, 11, tx(T_x_weight)); win_num(28, 11, d->weight / 10, 5); win_text(34, 11, "kg");
	cry(id);
	format(b, TEXT(d->desc));
	text_in(2, 14, 36, 13, b);
	pal_show();
	ui_state = UI_READ;
	do frame(); while (!(pad_new & (BUTTON_A | BUTTON_B | BUTTON_C | BUTTON_START)));
	ui_state = UI_NONE;
	sfx(SFX_BACK);
}

static void journal(void)
{
	u16 cur = 1, all = 1, dr = 1, seen = 0, got = 0;
	for (u16 i = 1; i <= N_MONS; i++) { seen += is_seen(i); got += is_caught(i); }
	while (1)
	{
		if (all) { ui_begin(); win_box(0, 0, 40, 28); win_text(2, 1, tx(T_x_seen)); win_num(9, 1, seen, 3); win_text(16, 1, tx(T_x_caught)); win_num(25, 1, got, 3); pal_show(); all = 0; dr = 1; }
		if (dr)
		{
			u16 top = (cur - 1) / 12 * 12 + 1;
			for (u16 i = 0; i < 12; i++)
			{
				u16 k = top + i;
				win_clear(1, 3 + i * 2, 25, 1);
				if (k > N_MONS) continue;
				win_num(2, 3 + i * 2, k, 3);
				if (is_caught(k)) win_put(6, 3 + i * 2, (UI_ATTR | T_FONT) + CH_STAR - 32);
				win_text(8, 3 + i * 2, is_seen(k) ? tx(mon_table[k].name) : "------");
				if (k == cur) PUT_CURSOR(1, 3 + i * 2, 1);
			}
			if (is_seen(cur)) picture(29, 5, cur); else win_clear(29, 5, 8, 8);
			dr = 0;
		}
		frame();
		u16 o = cur;
		if (pad_new & BUTTON_UP) cur = cur > 1 ? cur - 1 : N_MONS;
		if (pad_new & BUTTON_DOWN) cur = cur < N_MONS ? cur + 1 : 1;
		if (pad_new & BUTTON_LEFT) cur = cur > 12 ? cur - 12 : 1;
		if (pad_new & BUTTON_RIGHT) cur = min_(N_MONS, cur + 12);
		if (o != cur) { dr = 1; sfx(SFX_MOVE); }
		if (pad_new & (BUTTON_B | BUTTON_START)) { sfx(SFX_BACK); return; }
		if ((pad_new & (BUTTON_A | BUTTON_C)) && is_seen(cur)) { sfx(SFX_OK); journal_show(cur); all = 1; }
	}
}

// ---- main menu -------------------------------------------------------------------------------------------------------
static void card(void)
{
	u16 got = 0;
	for (u16 i = 1; i <= N_MONS; i++) got += is_caught(i);
	ui_begin();
	win_box(4, 5, 32, 17);
	win_text(7, 7, g.name);
	win_text(7, 10, tx(T_x_money)); win_text(22, 10, "$"); win_num(23, 10, g.money, 6);
	win_text(7, 12, tx(T_x_caught)); win_num(23, 12, got, 6);
	u32 s = g.playtime / 60; u16 m = s / 60;
	win_text(7, 14, tx(T_x_time)); win_num(22, 14, m / 60, 4); win_text(26, 14, ":"); win_num(27, 14, m % 60, 2); if (m % 60 < 10) win_text(27, 14, "0");
	win_text(7, 16, tx(T_x_day)); win_num(19, 16, g.day + 1, 4); win_num(24, 16, (u16)g.clock / 60, 2); win_text(26, 16, ":"); win_num(27, 16, (u16)g.clock % 60, 2); if ((u16)g.clock % 60 < 10) win_text(27, 16, "0");
	win_text(7, 18, tx(T_x_place)); win_text(16, 18, tx(map->name));
	pal_show();
	ui_state = UI_READ;
	do frame(); while (!(pad_new & (BUTTON_A | BUTTON_B | BUTTON_C | BUTTON_START)));
	ui_state = UI_NONE;
	sfx(SFX_BACK);
}

void menu_open(void)
{
	static const u16 m1[6] = {T_x_party_menu, T_x_bag_menu, T_x_book, T_x_card, T_x_save, T_x_close};
	static s16 cur;
	sfx(SFX_OK);
	party_status();
	while (1)
	{
		ui_overlay = 1;
		s16 r = choose(6, m1, -1, 1, 1, cur);
		ui_overlay = 0;
		if (r < 0 || r == 5) return;
		cur = r;
		if (r == 4) { dialog(game_save() ? T_x_saved : T_x_save_fail); window_rows(0); return; }
		if (r == 0 && !party_count()) { sfx(SFX_BUMP); continue; }
		screen_begin();
		if (r == 0) party_screen(1, 0, 0, 0, tx(T_x_party_menu));
		u16 used = 0;
		if (r == 1) used = bag_screen(0, NULL, 0);
		if (r == 2) journal();
		if (r == 3) card();
		screen_end();
		if (tp_on) return;
		if (used) return;
	}
}

// ---- story pictures --------------------------------------------------------------------------------------------------
extern const struct { u16 n, w, h, top, back, pal[45]; const u8 *const *tiles; const u16 *map; } picture_table[];

static void planes_clear(void)
{
	s16 z[2] = {0, 0};
	DMA_doDma(DMA_VRAM, z, VH, 2, 2); DMA_doDma(DMA_VSRAM, z, 0, 2, 2);
	DMA_doVRamFill(VA, 0x1000, 0, 1); VDP_waitDMACompletion();
	DMA_doVRamFill(VB, 0x1000, 0, 1); VDP_waitDMACompletion();
	VDP_setAutoInc(2);
}

u16 backdrop_shown(void) { return backdrop_on; }
void backdrop_reset(void) { backdrop_on = 0; }

static void pic_load(u16 k)                     // picture k on plane B, centred above the text box
{
	const u16 n = picture_table[k].n, w = picture_table[k].w, h = picture_table[k].h;
	for (u16 i = 0; i * 200 < n; i++) { lz4w_unpack(picture_table[k].tiles[i], scratch); tiles_load(T_MAP + i * 200, scratch, min_(200, n - i * 200)); }
	u16 x = (40 - w) / 2, y = picture_table[k].top == 0xFFFF ? (21 - h) / 2 : picture_table[k].top;
	for (u16 j = 0; j < h; j++) { DMA_queueDma(DMA_VRAM, (void *)(picture_table[k].map + j * w), VB + (y + j) * 128 + x * 2, w, 2); if ((j & 7) == 7) frame(); }
	frame();
	pal_goal[0] = picture_table[k].back;
	for (u16 i = 0; i < (k ? 1 : 3); i++) pal_set(1 + i * 16, picture_table[k].pal + i * 15, 15);
}
// The opening scene moves as in the original. Each cell of the picture that changes has its own tile (slot) after the
// picture's tiles; every frame of the animation says which slots get a new tile. The copies are spread over a few frames.
extern const u8 anim_tiles[];
extern const u16 anim_info[], anim_cell[], anim_pal[];
extern const u16 *const anim_block[];
static const u16 *anim_mask, *anim_ref;
static u16 anim_on, anim_k, anim_tick, anim_j;

#define ANIM_SLOT (T_MAP + anim_info[2])

static void anim_copy(u16 most)                 // queues the new tiles of the frame being shown, at most 'most' of them
{
	const u16 n = anim_info[1];
	for (; anim_j < n && most; anim_j++)
		if (!anim_mask || anim_mask[anim_j >> 4] & (1 << (anim_j & 15)))
		{
			DMA_queueDma(DMA_VRAM, (void *)(anim_tiles + (u32)*anim_ref++ * 32), (ANIM_SLOT + anim_j) * 32, 16, 2);
			most--;
		}
}

static void anim_start(u16 k)                   // block 0 is the whole first frame; block k (1..n) changes frame k-1 into k
{
	anim_mask = k ? anim_block[k] : 0;
	anim_ref = anim_block[k] + (k ? (anim_info[1] + 15) / 16 : 0);
	anim_j = 0;
}

void title_picture(void)
{
	planes_clear(); pic_load(0);
	pal_set(49, anim_pal, 10);                  // the picture's fourth palette shares palette 3 with the text box
	const u16 n = anim_info[1];
	for (u16 j = 0; j < n; j++)
	{
		const u16 c = anim_cell[j], i = c & 0x3FF;
		VDP_setTileMapXY(BG_B, (c & 0x6000) | (ANIM_SLOT + j), i % 40, i / 40);
	}
	anim_start(0);
	while (anim_j < n) { anim_copy(40); frame(); }
	anim_k = 0; anim_tick = 0; anim_on = 1;
}

void title_anim(void)                           // once a frame while the title screen shows
{
	if (!anim_on) return;
	if (++anim_tick >= anim_info[3]) { anim_tick = 0; anim_k = anim_k % anim_info[0] + 1; anim_start(anim_k); }
	anim_copy(40);
}

void title_anim_stop(void) { anim_on = 0; }

void backdrop(u16 kind, u16 id)
{
	if (!kind && !backdrop_on) return;
	fade_out(8);
	if (!kind) { backdrop_on = 0; map_redraw(); fade_in(8); return; }
	sprites_begin(); sprites_end();
	window_rows(0);
	planes_clear();
	backdrop_on = 1;
	if (kind == 1 && id) pic_load(id);
	if (kind > 1)
	{
		const u8 *p = kind == 2 ? mon_table[id].gfx : trainer_table[npc_table[id].sheet].tiles;
		u16 m[8];
		pic_load(4);                            // plain backdrop
		lz4w_unpack(p, scratch);
		tiles_load(T_PIC, scratch, 64);
		for (u16 y = 0; y < 8; y++)
		{
			for (u16 x = 0; x < 8; x++) m[x] = TILE_ATTR_FULL(PAL1, 1, 0, 0, T_PIC + (x >> 2) * 32 + (y >> 2) * 16 + (x & 3) * 4 + (y & 3));
			DMA_queueDma(DMA_VRAM, m, VA + (6 + y) * 128 + 32, 8, 2); frame();
		}
		pal_set(17, kind == 2 ? mon_table[id].pal : trainer_table[npc_table[id].sheet].pal, 15);
	}
	pal_set(59, ui_pal, 5);
	fade_in(8);
}

static void two_pictures(u16 a, u16 b, u16 text)        // evolution and trades
{
	ui_begin();
	win_box(0, 0, 40, 21);
	picture(16, 6, a);
	fade_in(8);
	char n1[20], n2[20];
	strcpy(n1, txt_arg[ARG_NAME]); format(n2, TEXT(mon_table[b].name));
	if (text == T_x_evolved) { dialog(T_x_evolving); window_rows(28); txt_arg[ARG_NAME] = n1; }
	for (u16 i = 0; i < 6; i++) { for (u16 k = 17; k < 32; k++) pal_now[k] = (i & 1) ? pal_goal[k] : 0xEEE; pal_touch(); sfx(SFX_MOVE); wait_frames(12 - i); }
	picture(16, 6, b);
	sfx(SFX_CATCH);
	txt_arg[ARG_NAME] = n1; txt_arg[ARG_TARGET] = n2;
	dialog(text);
	fade_out(8);
}

void trade_show(u16 a, u16 b)
{
	static char n[20];
	screen_begin();
	format(n, TEXT(mon_table[a].name)); txt_arg[ARG_NAME] = n;
	two_pictures(a, b, T_x_traded);
	screen_end();
}

void evolve_show(Mon *m, u16 to)
{
	u16 was = m->id;
	txt_arg[ARG_NAME] = mon_name(m);
	two_pictures(was, to, T_x_evolved);
	ui_begin(); pal_show();
	u16 lv = m->level;
	mon_evolve(m, to);
	learn_levels(m, lv - 1);
	fade_out(8);
}

void missions_show(void) {}

void dojo(u16 v, u16 technique)                 // earlier shapes of a monster, or techniques it has forgotten
{
	Mon *m = mon_by_iid(g.vars[v]);
	u16 o[24], id[24], n = 0;
	if (!m) return;
	screen_begin();
	if (technique)
	{
		for (const u16 *p = mon_table[m->id].moves; *p != 0xFFFF && n < 23; p += 2)
		{
			u16 k; for (k = 0; k < 4; k++) if (m->moves[k] == p[1]) break;
			if (k == 4 && (p[0] & 255) <= m->level && p[0] >> 8 != 1) { id[n] = p[1]; o[n++] = tech_table[p[1]].name; }
		}
		if (!n) g.vars[V_dojo_notech] = STR_on;
		else
		{
			dialog(T_x_learn_which); window_rows(28);
			s16 r = choose(n, o, 8, 1, 1, 0);
			if (r >= 0) mon_learn(m, id[r], 1);
		}
	}
	else
	{
		u16 st = mon_table[m->id].stage;
		for (u16 i = 1; i <= N_MONS && n < 23; i++) for (const u16 *e = mon_table[i].evos; *e; e += 5)
			if (e[0] == m->id && mon_table[i].stage < st)
			{
				id[n] = i; o[n++] = mon_table[i].name;
				if (st == 2) for (u16 j = 1; j <= N_MONS && n < 23; j++) for (const u16 *q = mon_table[j].evos; *q; q += 5) if (q[0] == i && mon_table[j].stage == 0) { id[n] = j; o[n++] = mon_table[j].name; break; }
				break;
			}
		if (n)
		{
			s16 r = choose(n, o, 8, 4, 1, 0);
			if (r >= 0) { txt_arg[ARG_NAME] = mon_name(m); two_pictures(m->id, id[r], T_x_evolved); mon_evolve(m, id[r]); }
		}
	}
	screen_end();
}
