// Tuxemon for the Mega Drive - shared definitions. GPLv3, based on the Tuxemon project.
#pragma once
#include <genesis.h>
#include "world.h"
#include "battle.h"
#include "sound_data.h"

#define TEXT(id) (text_tables[lang][id])
#define min_(a, b) ((a) < (b) ? (a) : (b))
#define max_(a, b) ((a) > (b) ? (a) : (b))

// ---- video memory ------------------------------------------------------------------------------------------------
#define VB 0xC000                       // plane B: scenery below the characters
#define VW 0xD000                       // window: boxes and menus
#define VA 0xE000                       // plane A: scenery above the characters
#define VH 0xF000
#define VS 0xF400
#define T_SOLID 1                       // 1..15: plain tiles, one per colour
#define T_MAP 16
#define T_CHARS 796                     // characters, pictures of menus
#define T_FRAME 1523
#define T_FONT (T_FRAME - N_FONT)
#define T_BUBBLE (T_FONT - 4)
#define T_GRASS (T_BUBBLE - 8)
#define T_CHARS_END T_GRASS
#define UI_ATTR 0xE000                  // palette 3, high priority
#define WHITE_ 11
#define GREY_ 12
#define BLUE_ 13
#define INK_ 14
#define RED_ 15

// ---- data ---------------------------------------------------------------------------------------------------------
typedef struct { u8 x, y, w, h; const u16 *cond, *act; } Event;
typedef struct { u16 tile, frames, ticks, pad; const u32 *data; } TileAnim;
typedef struct {
	u8 w, h, flags, n_anims;
	u16 n_tiles, n_events, name, desc, side[4];
	const u32 *tiles; const u16 *blocks, *grid, *col, *pal; const u16 *sprites; const TileAnim *anims; const Event *events;
} MapDef;
#define MF_INSIDE 1
#define MF_CLINIC 2
#define MF_CLAMP 4
typedef struct { u8 w, h, frames, pad; const u8 *data; } SpriteDef;
typedef struct { u16 name, sprite, sheet; } NpcDef;
typedef struct { u16 text, item, mon; } ValueDef;
extern const MapDef maps[];
extern const SpriteDef sprite_table[];
extern const NpcDef npc_table[];
extern const ValueDef value_text[];
extern const u8 *const *const text_tables[];
extern u16 lang;                        // 0 English, 1 Brazilian Portuguese
extern const u16 *const zone_table[], *const shop_table[];
extern const u16 look_pal[][10], ui_pal[5], look_sheet[];
extern const u32 font_tiles[], frame_tiles[], bubble_tiles[], grass_tiles[];
extern const u8 grass_lut[][16];

// ---- monsters -----------------------------------------------------------------------------------------------------
enum { S_ARMOUR, S_DODGE, S_HP, S_MELEE, S_RANGED, S_SPEED, N_STATS };
#define NAME_LEN 12
typedef struct {
	u16 id, iid, hp;                // id 0 = empty slot
	u32 exp;
	u16 stat[N_STATS];
	u16 moves[4];
	u8 iv[N_STATS], tp[N_STATS];
	u8 level, gender, bond, taste_cold, taste_warm, plague, status, item;
	u8 exp_mod, money_mod;
	char name[NAME_LEN + 1];
	u8 pad;
} Mon;
#define PARTY 6
#define BOX 40
#define QUARANTINE_MAX 12

// ---- everything that is saved ---------------------------------------------------------------------------------------
typedef struct {
	u16 version, map, x, y, dir;
	u16 look, env, song;
	u16 faint_map, faint_x, faint_y;
	u32 money, bill, clock, playtime;
	u16 day, next_iid, n_box, steps, n_quarantine, swimming, repel;
	u16 daycare_steps;
	u32 trackers;
	char name[NAME_LEN + 1]; u8 text_speed;
	u16 vars[N_VARS];
	u8 outcome[N_NPCS], wins[N_NPCS];
	u8 bag[N_ITEMS + 1];
	u8 seen[(N_MONS + 8) / 8], caught[(N_MONS + 8) / 8];
	Mon party[PARTY], box[BOX], quarantine[QUARANTINE_MAX], daycare[2];
} Game;
extern Game g;

// ---- video.c --------------------------------------------------------------------------------------------------------
extern u16 pad, pad_new, frame_count;
extern u16 pal_now[64], pal_goal[64];
void video_init(void);
void frame(void);                                       // waits for the vertical blank and reads the pad
void wait_frames(u16 n);
void pal_set(u16 from, const u16 *c, u16 n);            // goal colours; shown by pal_show or a fade
void pal_show(void);
void pal_touch(void);                                   // pal_now was changed by hand
void fade_out(u16 ticks);
void fade_in(u16 ticks);
void plane_paper(void);
void win_clear(u16 x, u16 y, u16 w, u16 h);
void win_put(u16 x, u16 y, u16 tile);
void win_fill(u16 x, u16 y, u16 w, u16 h, u16 tile);
void win_box(u16 x, u16 y, u16 w, u16 h);
void win_text(u16 x, u16 y, const char *s);             // already formatted text
void win_num(u16 x, u16 y, s32 n, u16 digits);          // right aligned
void win_picture(u16 x, u16 y, u16 w, u16 h, u16 tile); // sprite order (columns)
void win_flush(void);
void window_rows(s16 rows);                             // >0 from the top, <0 from the bottom, 0 hidden
void tiles_load(u16 tile, const void *data, u16 n);
void sprites_begin(void);
void sprite_add(s16 x, s16 y, u16 size, u16 attr);
void sprites_end(void);
void rnd_seed(void);
u16 rnd(u16 n);                                         // 0..n-1
extern u8 scratch[8192];                                // shared work area (4 byte aligned)

// ---- text.c ---------------------------------------------------------------------------------------------------------
extern const char *txt_arg[8];
enum { ARG_USER, ARG_TARGET, ARG_NAME, ARG_MOVE, ARG_ITEM, ARG_STATUS, ARG_AMOUNT, ARG_EXTRA };
char *format(char *out, const u8 *in);                  // expands names, variables, money...
char *put_num(char *out, s32 n);
const char *fmt(u16 text);                              // formatted into a rotating buffer
const char *num_(s32 n);
typedef struct { const u8 *src; char *line; u16 pos, shown, lines, wait, open, top; } Dialog;
extern Dialog dlg;
extern u16 ui_overlay, ui_state;
enum { UI_NONE, UI_LIST, UI_KEYS, UI_BATTLE, UI_MOVES, UI_PARTY, UI_BAG, UI_SHOP, UI_READ, UI_LOOK };
void overlay_show(u16 x, u16 y, u16 w, u16 h);
void overlay_hide(void);
void grass_step(void);
void dialog_open(u16 text, u16 top);
u16 dialog_step(void);                                  // 1 when the last page was closed
void dialog(u16 text);                                  // whole conversation, blocking (menus and battles)
void message(const char *s);                            // same, for an already formatted text
s16 choose(u16 n, const u16 *texts, s16 x, s16 y, u16 can_cancel, s16 start);      // list in a box; -1 = cancelled
s16 choose_yes(void);
void keyboard(char *name, u16 prompt, const char *initial);

// ---- world.c --------------------------------------------------------------------------------------------------------
typedef struct {
	u8 used, sprite, dir, moving;
	u16 npc;
	s16 x, y, px, py;                                // cell, pixel inside the map
	u16 tile, shown, step, speed;                    // video tile, frame shown, animation
	u8 path[40]; u16 path_n, path_i, blocked;
	u8 wander, hop, bubble, face_after;
	u16 wander_t;
	u8 bx0, by0, bx1, by1;
	u8 lut, shop, hidden, locked;
	s16 goal_x, goal_y;
} Char;
#define MAX_CHARS 20
extern Char chars[MAX_CHARS];
extern const MapDef *map;
extern u16 map_id, controls_locked, just_moved, faces_x, faces_y, pressed_a;
extern s16 cam_x, cam_y, cam_fixed;
extern const s8 DX[4], DY[4];
void map_load(u16 id, u16 x, u16 y, u16 dir);
void map_redraw(void);                                  // after menus and battles
void map_palette(void);
void world_frame(void);
void world_loop(void);
Char *char_find(u16 npc);
Char *char_create(u16 npc, s16 x, s16 y);
void char_remove(u16 npc);
void char_face(Char *c, u16 dir);
u16 dir_to(Char *a, Char *b);
u16 path_make(Char *c, s16 x, s16 y);
void player_look(u16 look);
void remove_collision(void);
void set_layer(u16 n);
void world_hide(void);                                  // before a full screen menu or battle
extern u16 layer, game_hour;
u16 is_night(void);
u16 is_day(void);

// ---- events.c -------------------------------------------------------------------------------------------------------
void events_reset(void);
void events_run(void);
u16 events_busy(void);
extern u16 tp_map, tp_x, tp_y, tp_dir, tp_on;
s16 var_num(u16 v);
void var_set_num(u16 v, s16 n);
Mon *mon_by_iid(u16 value);
void party_status(void);

// ---- monster.c ------------------------------------------------------------------------------------------------------
extern Mon foe[PARTY];                                  // party of the current opponent
void mon_make(Mon *m, u16 id, u16 level);
void mon_stats(Mon *m);
void mon_heal(Mon *m);
u16 party_count(void);
u16 party_alive(void);
u16 party_add(Mon *m);                                  // 1 = party, 2 = box, 0 = nowhere
void party_remove(Mon *m);
u32 exp_for(u16 level);
u16 mon_learn(Mon *m, u16 tech, u16 ask);
void mon_seen(u16 id);
void mon_caught(u16 id);
u16 is_seen(u16 id);
u16 is_caught(u16 id);
const char *mon_name(const Mon *m);
u16 mon_evolves(Mon *m, u16 item);                      // next species or 0
void mon_evolve(Mon *m, u16 to);
u16 mon_gain(Mon *m, u32 exp);                          // levels gained
void clean_party(void);

// ---- battle.c, menu.c -----------------------------------------------------------------------------------------------
enum { R_NONE, R_WON, R_LOST, R_DRAW, R_RAN };
u16 battle(u16 npc, u16 doubles);                       // npc 0 = wild; the opponents are in foe[]
void npc_mon_add(u16 npc, u16 id, u16 level, u16 exp_mod, u16 money_mod);
void npc_mon_clear(void);
Mon *npc_mon_last(void);
void npc_party(u16 npc);                                // fills foe[]
void npc_plague(u16 npc);
void menu_open(void);
void shop_open(u16 shop, u16 kind);
void pc_open(void);
void daycare_open(void);
void journal_show(u16 mon);
s16 pick_monster(u16 filter, u16 value, u16 must);      // index, -1 cancelled, -2 nobody fits
void screen_begin(void);                                // full screen menu
void screen_end(void);
u16 game_save(void);
u16 game_load(void);
void missions_show(void);
void dojo(u16 var, u16 technique);
void backdrop(u16 kind, u16 id);
u16 backdrop_shown(void);
void trade_show(u16 a, u16 b);
void evolve_show(Mon *m, u16 to);
void item_add(u16 item, s16 n);
void learn_pending(Mon *m);

// ---- sound.c --------------------------------------------------------------------------------------------------------
enum { SFX_MOVE, SFX_OK, SFX_BACK, SFX_BUMP, SFX_COIN, SFX_HIT, SFX_FAINT, SFX_LEVEL, SFX_CATCH, SFX_BALL, SFX_HEAL, SFX_STAIRS, SFX_JUMP, SFX_FLEE, SFX_STATUS };
void sound_init(void);
void music(u16 song);
void sfx(u16 n);
void cry(u16 mon);                                      // voice of a monster
