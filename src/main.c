// Boot, title screen, new game and saving.
#include "game.h"

Game g;
#define SAVE_VERSION 1
#define MAGIC 0x5458
extern void title_picture(void), title_anim(void), title_anim_stop(void);

// ---- saving: two copies in battery memory, each with a check sum ------------------------------------------------------
static u16 sum_of(const u8 *p, u16 n) { u16 a = 1, b = 0; while (n--) { a += *p++; b += a; } return b ^ a; }

static u16 slot_write(u16 at)
{
	const u8 *p = (const u8 *)&g;
	u16 s = sum_of(p, sizeof g);
	SRAM_enable();
	SRAM_writeWord(at, 0);
	for (u16 i = 0; i < sizeof g; i++) SRAM_writeByte(at + 4 + i, p[i]);
	SRAM_writeWord(at + 2, s);
	SRAM_writeWord(at, MAGIC);
	u16 ok = SRAM_readWord(at) == MAGIC && SRAM_readWord(at + 2) == s;
	SRAM_disable();
	return ok;
}

static u16 slot_read(u16 at)
{
	u8 *p = (u8 *)&g;
	SRAM_enableRO();
	u16 m = SRAM_readWord(at), s = SRAM_readWord(at + 2);
	if (m == MAGIC) for (u16 i = 0; i < sizeof g; i++) p[i] = SRAM_readByte(at + 4 + i);
	SRAM_disable();
	return m == MAGIC && s == sum_of(p, sizeof g) && g.version == SAVE_VERSION;
}

u16 game_save(void)
{
	g.map = map_id; g.x = chars[0].x; g.y = chars[0].y; g.dir = chars[0].dir;
	return slot_write(0) & slot_write(0x4000);
}

u16 game_load(void) { return slot_read(0) || slot_read(0x4000); }

// ---- language: kept apart from the games, at the end of the battery memory ---------------------------------------------
u16 lang;
#define LANG_AT 0x7FF0

static u16 lang_read(void)              // 0 when nobody has chosen yet
{
	SRAM_enableRO();
	u16 a = SRAM_readWord(LANG_AT), b = SRAM_readWord(LANG_AT + 2);
	SRAM_disable();
	if (a != (u16)~b || a > 1) return 0;
	lang = a;
	return 1;
}

static void lang_write(void)
{
	SRAM_enable();
	SRAM_writeWord(LANG_AT, lang); SRAM_writeWord(LANG_AT + 2, ~lang);
	SRAM_disable();
}

static void ask_language(void)
{
	static const char *const l[2] = {"English", "Portugu\222s"};
	u16 cur = 0;
	win_clear(0, 0, 40, 28); window_rows(28);
	pal_set(59, ui_pal, 5);
	win_box(0, 0, 40, 28); win_text(8, 8, "Choose your language"); win_text(8, 10, "Escolha o idioma");
	fade_in(8);
	do
	{
		for (u16 i = 0; i < 2; i++) { win_text(15, 15 + i * 3, l[i]); win_put(13, 15 + i * 3, (UI_ATTR | T_FONT) + (i == cur ? CH_CURSOR : 32) - 32); }
		frame();
		if (pad_new & (BUTTON_UP | BUTTON_DOWN)) { cur ^= 1; sfx(SFX_MOVE); }
	}
	while (!(pad_new & (BUTTON_A | BUTTON_C | BUTTON_START)));
	sfx(SFX_OK);
	lang = cur; lang_write();
	fade_out(8);
}

// ---- beginning -------------------------------------------------------------------------------------------------------
static void new_game(void)
{
	static const char *const names[N_LOOKS] = {"Red", "Kai", "Robin", "Ana", "Sam", "Tux"};
	memset(&g, 0, sizeof g);
	g.version = SAVE_VERSION;
	g.money = 500;
	g.clock = 9 * 60;
	g.faint_map = MAP_SPYDER_BEDROOM; g.faint_x = 6; g.faint_y = 5;
	// appearance
	s16 cur = 0, dr = 1;
	win_clear(0, 0, 40, 28); window_rows(28);
	plane_paper();
	win_box(0, 0, 40, 28);
	win_text(13, 3, fmt(T_x_choose_look));
	win_text(8, 24, fmt(T_x_choose_help));
	while (1)
	{
		if (dr)
		{
			const PicDef *b = &trainer_table[0];
						b += look_sheet[cur];
			lz4w_unpack(b->tiles, scratch);
			tiles_load(800, scratch, 64);
			pal_set(17, b->pal, 15); pal_set(59, ui_pal, 5); pal_goal[0] = 0;
			for (u16 q = 0; q < 4; q++) for (u16 i = 0; i < 4; i++) for (u16 j = 0; j < 4; j++) win_put(16 + (q >> 1) * 4 + i, 9 + (q & 1) * 4 + j, TILE_ATTR_FULL(PAL1, 1, 0, 0, 800 + q * 16 + i * 4 + j));
			if (dr == 1) fade_in(8); else pal_show();
			dr = 0;
		}
		frame();
		if (pad_new & BUTTON_LEFT) { cur = cur ? cur - 1 : N_LOOKS - 1; dr = 2; sfx(SFX_MOVE); }
		if (pad_new & BUTTON_RIGHT) { cur = cur + 1 < N_LOOKS ? cur + 1 : 0; dr = 2; sfx(SFX_MOVE); }
		if (pad_new & (BUTTON_A | BUTTON_C | BUTTON_START)) break;
	}
	sfx(SFX_OK);
	g.look = cur;
	strcpy(g.name, names[cur]);                                     // the shopkeeper asks for the real one
	rnd_seed();
	fade_out(16);
	window_rows(0);
	g.vars[V_cathedral_share] = 0x4000 | (50 + 0x2000);             // the bank of the cathedral: half now, a tenth of interest
	g.vars[V_cathedral_interest] = 0x4000 | (10 + 0x2000);
	g.vars[V_cathedral_fee] = 0x4000 | (100 + 0x2000);
	g.vars[V_scoop_coeff] = 0x4000 | (50 + 0x2000);
	map_load(MAP_SPYDER_BEDROOM, 4, 4, 1);
}

u16 test_song;                          // written by tools/test_music.py

static void title(void)
{
	u16 saved = game_load();
	if (!lang_read()) ask_language();
	while (1)
	{
		static const u16 m1[3] = {T_x_continue, T_x_new_game, T_x_language};
		window_rows(0);
		title_picture();
		pal_set(59, ui_pal, 5);
		win_clear(0, 0, 40, 28);
		win_box(0, 18, 40, 10);
		win_text(14, 20, fmt(T_x_press_start));
		win_text(2, 23, fmt(T_x_credit)); win_text(2, 25, "tuxemon.org - GPLv3 - art CC BY-SA");
		window_rows(-10);
		fade_in(16);
		do { title_anim(); frame(); if (test_song) { music(test_song); test_song = 0; } if (!(frame_count & 31)) { if (frame_count & 32) win_fill(14, 20, 12, 1, UI_ATTR | (T_FRAME + 4)); else win_text(14, 20, fmt(T_x_press_start)); } }
		while (!(pad_new & (BUTTON_START | BUTTON_A | BUTTON_C)));
		sfx(SFX_OK);
		rnd_seed();
		win_box(0, 18, 40, 10);
		static u16 cur; const u16 top = saved ? 0 : 1; cur = top;
		while (1)
		{
			for (u16 i = top; i < 3; i++) { u16 y = (saved ? 20 : 19) + i * 2; win_text(15, y, fmt(m1[i])); win_put(13, y, (UI_ATTR | T_FONT) + (i == cur ? CH_CURSOR : 32) - 32); }
			title_anim(); frame();
			if (pad_new & BUTTON_UP) { cur = cur > top ? cur - 1 : 2; sfx(SFX_MOVE); }
			if (pad_new & BUTTON_DOWN) { cur = cur < 2 ? cur + 1 : top; sfx(SFX_MOVE); }
			if (!(pad_new & (BUTTON_A | BUTTON_C | BUTTON_START | BUTTON_B))) continue;
			if (cur < 2 || (pad_new & BUTTON_B)) break;
			lang ^= 1; lang_write(); sfx(SFX_OK);
			win_box(0, 18, 40, 10);
		}
		if (pad_new & BUTTON_B) { fade_out(8); continue; }
		sfx(SFX_OK);
		title_anim_stop();
		if (cur) break;
		fade_out(16);
		window_rows(0);
		u16 s = g.song;
		map_load(g.map, g.x, g.y, g.dir);
		g.song = 0; (void)s;
		return;
	}
	fade_out(16);
	new_game();
}

int main(bool hard)
{
	(void)hard;
	video_init();
	sound_init();
	music(TUNE_TITLE);
	title();
	events_run();
	for (u16 i = 0; i < 8; i++) { world_frame(); frame(); }
	fade_in(16);
	world_loop();
	return 0;
}
