// The overworld: maps, scrolling, characters, path finding, day and night.
#include "game.h"

Char chars[MAX_CHARS];
const MapDef *map;
u16 map_id, controls_locked, just_moved, faces_x, faces_y, pressed_a, layer, game_hour;
s16 cam_x, cam_y, cam_fixed;
const s8 DX[4] = {0, 0, -1, 1}, DY[4] = {-1, 1, 0, 0};
#define PL (&chars[0])
#define MAXCELLS 1600
static u16 col[MAXCELLS];
static u16 row_of[64];                          // y * width
static u16 spr_tiles[2][256 / 2 * 1];           // recoloured frames waiting for the blank
static u8 luts[12][256];                        // palette change of each character sheet, two pixels at a time
static s16 lut_sprite[12];
static u16 n_luts, next_tile, anim_t[64], anim_f[64];
static s16 drawn_x, drawn_y;                    // top left cell in the planes
static u16 grass_t, grass_x, grass_y;
static u32 clock_t;
#define OUT 0xFFFF

static u16 cell_col(s16 x, s16 y) { return (u16)x < map->w && (u16)y < map->h ? col[row_of[y] + x] : 0; }

// ---- background ------------------------------------------------------------------------------------------------------
static u16 cbuf[2][4][32], rbuf[2][4][64];

static const u16 *block_at(s16 x, s16 y)
{
	static const u16 none[8];
	if ((u16)x >= map->w || (u16)y >= map->h) return none;
	return map->blocks + map->grid[row_of[y] + x] * 8;
}

static void draw_column(s16 cx, s16 cy, u16 k)  // column of cells cx, 16 cells starting at row cy
{
	for (u16 i = 0; i < 16; i++)
	{
		const u16 *b = block_at(cx, cy + i);
		u16 r = ((cy + i) & 15) * 2;
		u16 (*c)[32] = cbuf[k];
		c[0][r] = b[0]; c[1][r] = b[1]; c[0][r + 1] = b[2]; c[1][r + 1] = b[3];
		c[2][r] = b[4]; c[3][r] = b[5]; c[2][r + 1] = b[6]; c[3][r + 1] = b[7];
	}
	u16 a = (cx & 31) * 4;
	DMA_queueDma(DMA_VRAM, cbuf[k][0], VB + a, 32, 128); DMA_queueDma(DMA_VRAM, cbuf[k][1], VB + a + 2, 32, 128);
	DMA_queueDma(DMA_VRAM, cbuf[k][2], VA + a, 32, 128); DMA_queueDma(DMA_VRAM, cbuf[k][3], VA + a + 2, 32, 128);
}

static void draw_row(s16 cx, s16 cy, u16 k)     // row of cells cy, 32 cells starting at column cx
{
	for (u16 i = 0; i < 32; i++)
	{
		const u16 *b = block_at(cx + i, cy);
		u16 c = ((cx + i) & 31) * 2;
		u16 (*r)[64] = rbuf[k];
		r[0][c] = b[0]; r[0][c + 1] = b[1]; r[1][c] = b[2]; r[1][c + 1] = b[3];
		r[2][c] = b[4]; r[2][c + 1] = b[5]; r[3][c] = b[6]; r[3][c + 1] = b[7];
	}
	u16 a = (cy & 15) * 256;
	DMA_queueDma(DMA_VRAM, rbuf[k][0], VB + a, 128, 2);     // both tile rows are neighbours in the plane
	DMA_queueDma(DMA_VRAM, rbuf[k][2], VA + a, 128, 2);
}

static void camera_goal(s16 *x, s16 *y)
{
	if (cam_fixed) { *x = cam_x; *y = cam_y; }
	else { *x = PL->px + 8 - 160; *y = PL->py + 8 - 112; }
	s16 w = map->w * 16, h = map->h * 16;
	if (w <= 320) *x = (w - 320) / 2; else if (map->flags & MF_CLAMP) *x = clamp(*x, 0, w - 320);
	if (h <= 224) *y = (h - 224) / 2; else if (map->flags & MF_CLAMP) *y = clamp(*y, 0, h - 224);
}

static void scroll_show(void)
{
	static s16 hs[2], vs[2];
	hs[0] = hs[1] = -cam_x; vs[0] = vs[1] = cam_y;
	DMA_queueDma(DMA_VRAM, hs, VH, 2, 2);
	DMA_queueDma(DMA_VSRAM, vs, 0, 2, 2);
}

static void scroll_to(s16 x, s16 y)
{
	cam_x = x; cam_y = y;
	s16 cx = (x >> 4) - 1, cy = y >> 4;
	u16 k = 0;
	if (abs(cx - drawn_x) > 2 || abs(cy - drawn_y) > 2)
	{
		for (u16 i = 0; i < 16; i++) { draw_row(cx, cy + i, i & 1); if (i & 1) SYS_doVBlankProcess(); }
		drawn_x = cx; drawn_y = cy;
	}
	while (drawn_x < cx && k < 2) { draw_column(drawn_x + 32, drawn_y, k++); drawn_x++; }
	while (drawn_x > cx && k < 2) { drawn_x--; draw_column(drawn_x, drawn_y, k++); }
	k = 0;
	while (drawn_y < cy && k < 2) { draw_row(drawn_x, drawn_y + 16, k++); drawn_y++; }
	while (drawn_y > cy && k < 2) { drawn_y--; draw_row(drawn_x, drawn_y, k++); }
	scroll_show();
}

void overlay_show(u16 x, u16 y, u16 w, u16 h)    // copies a box of the window to the plane in front of the world
{
	extern void win_get(u16 x, u16 y, u16 w, u16 h, u16 *to);
	u16 *b = (u16 *)scratch, px = (cam_x + 4) >> 3, py = (cam_y + 4) >> 3;
	win_get(x, y, w, h, b);
	for (u16 j = 0; j < h; j++, b += w)
	{
		u16 r = VA + ((py + y + j) & 31) * 128, c = (px + x) & 63, n = min_(w, 64 - c);
		DMA_queueDma(DMA_VRAM, b, r + c * 2, n, 2);
		if (n < w) DMA_queueDma(DMA_VRAM, b + n, r, w - n, 2);
	}
}

void overlay_hide(void) { drawn_x = -1000; scroll_to(cam_x, cam_y); }

// ---- day, night and colour layers ------------------------------------------------------------------------------------
u16 is_night(void) { return game_hour >= 20 || game_hour < 4; }
u16 is_day(void) { return game_hour >= 6 && game_hour < 18; }

static u16 tint(u16 c)
{
	u16 r = c >> 1 & 7, gr = c >> 5 & 7, b = c >> 9 & 7;
	if (layer == 1) { r = (r * 5 + 9) >> 3; gr = (gr * 5 + 4) >> 3; b = (b * 4) >> 3; }               // old memories
	else if (layer == 2) r = gr = b = 0;
	else if (layer == 3) { r = r * 5 >> 3; gr = gr * 5 >> 3; b = b * 5 >> 3; }                        // torch light
	else if (is_night() && !(map->flags & MF_INSIDE)) { r = r * 4 >> 3; gr = gr * 5 >> 3; b = min_(7, (b * 6 + 10) >> 3); }
	return r << 1 | gr << 5 | b << 9;
}

void map_palette(void)
{
	for (u16 i = 0; i < 48; i++) pal_goal[i] = (i & 15) ? tint(map->pal[i]) : 0;
	const u16 *p = look_pal[PL->sprite];
	for (u16 i = 0; i < 10; i++) pal_goal[49 + i] = tint(p[i]);
	pal_goal[48] = 0;
	memcpy(pal_goal + 59, ui_pal, 10);
}

void set_layer(u16 n) { if (layer != n) { layer = n; map_palette(); pal_show(); } }

static void clock_step(void)            // one game hour lasts one minute
{
	if (++clock_t < 60) return;
	clock_t = 0;
	if (++g.clock >= 24 * 60) { g.clock = 0; g.day++; }
	u16 h = (u16)g.clock / 60;
	if (h != game_hour)
	{
		u16 n = is_night();
		game_hour = h;
		if (n != is_night() && !(map->flags & MF_INSIDE)) { map_palette(); pal_show(); }
	}
}

// ---- characters ------------------------------------------------------------------------------------------------------
Char *char_find(u16 npc)
{
	if (!npc) return PL;
	for (Char *c = chars + 1; c < chars + MAX_CHARS; c++) if (c->used && c->npc == npc) return c;
	return NULL;
}

static void frame_load(Char *c, u16 f)          // video tiles of one character frame
{
	static u16 k, when;
	const SpriteDef *d = &sprite_table[c->sprite];
	u16 n = d->w * d->h;
	const u8 *from = d->data + (f * n) * 32;
	if (c->lut == 0xFF) { DMA_queueDma(DMA_VRAM, (void *)from, c->tile * 32, n * 16, 2); c->shown = f; return; }
	if (when != frame_count) { when = frame_count; k = 0; }
	if (k >= 2) return;                     // two a frame are enough; the rest waits
	u8 *to = (u8 *)spr_tiles[k++];
	const u8 *l = luts[c->lut];
	for (u16 i = n * 8; i--;) { *to++ = l[*from++]; *to++ = l[*from++]; *to++ = l[*from++]; *to++ = l[*from++]; }
	DMA_queueDma(DMA_VRAM, spr_tiles[k - 1], c->tile * 32, n * 16, 2);
	c->shown = f;
}

static u8 lut_for(u16 sprite)
{
	for (u16 i = 0; i < n_luts; i++) if (lut_sprite[i] == sprite) return i;
	const u16 *p = map->sprites;
	while (*p != 0xFFFF && *p != sprite) p += 9;
	if (*p == 0xFFFF || n_luts >= 12) return 0xFF;
	const u8 *m = (const u8 *)(p + 1);
	u8 *l = luts[n_luts];
	for (u16 a = 0; a < 16; a++) for (u16 b = 0; b < 16; b++) *l++ = m[a] << 4 | m[b];
	lut_sprite[n_luts] = sprite;
	return n_luts++;
}

static void char_tiles(Char *c)                  // takes video memory and loads the first frame
{
	const SpriteDef *d = &sprite_table[c->sprite];
	u16 n = d->w * d->h;
	c->tile = 0;
	if (next_tile + n > T_CHARS_END)
	{	// reuse the place of somebody that left
		return;
	}
	c->tile = next_tile; next_tile += n;
	c->shown = 0xFFFF;
	if (c != PL) c->lut = lut_for(c->sprite);
	if (d->frames == 1)                     // props are loaded once, whatever their size
	{
		const u8 *from = d->data, *l = luts[c->lut == 0xFF ? 0 : c->lut];
		u8 *to = scratch;
		for (u16 i = n * 32; i--;) *to++ = l[*from++];
		tiles_load(c->tile, scratch, n);
		c->shown = 0;
	}
}

Char *char_create(u16 npc, s16 x, s16 y)
{
	Char *c = char_find(npc);
	if (!c)
	{
		for (c = chars + 1; c < chars + MAX_CHARS && c->used; c++);
		if (c == chars + MAX_CHARS) return NULL;
		u16 sp = npc_table[npc].sprite, tile = 0;
		// a removed character of the same size leaves its tiles behind
		if (c->tile && sprite_table[c->sprite].w == sprite_table[sp].w && sprite_table[c->sprite].h == sprite_table[sp].h) tile = c->tile;
		memset(c, 0, sizeof *c);
		c->used = 1; c->npc = npc; c->sprite = sp; c->dir = 1;
		if (tile) { u16 keep = next_tile; next_tile = tile; char_tiles(c); next_tile = keep; }
		else char_tiles(c);
	}
	c->x = x; c->y = y; c->px = x * 16; c->py = y * 16; c->moving = 0; c->path_n = 0;
	c->goal_x = -1;
	c->bx0 = 255;
	return c;
}

void char_remove(u16 npc) { Char *c = char_find(npc); if (c && c != PL) { c->used = 0; if (c->bubble) c->bubble = 0; } }

void char_face(Char *c, u16 dir) { if (c && !c->moving) c->dir = dir; }

u16 dir_to(Char *a, Char *b)
{
	s16 x = b->x - a->x, y = b->y - a->y;
	if (abs(x) > abs(y)) return x < 0 ? 2 : 3;
	return y < 0 ? 0 : 1;
}

void player_look(u16 look)                      // 0 normal, 1 swimming, 2 invisible
{
	PL->hidden = look == 2;
	u16 s = look == 1 ? SPRITE_SWIMMER : g.look;
	if (PL->sprite != s) { PL->sprite = s; PL->shown = 0xFFFF; map_palette(); pal_show(); }
}

static Char *char_at(s16 x, s16 y)
{
	for (Char *c = chars; c < chars + MAX_CHARS; c++) if (c->used && c->x == x && c->y == y) return c;
	return NULL;
}

static u16 can_go(Char *c, s16 x, s16 y, u16 d, u16 people)
{
	if (!(cell_col(x, y) >> (4 + d) & 1)) return 0;
	u16 n = cell_col(x + DX[d], y + DY[d]);
	if (!(n >> d & 1)) return 0;
	if ((n & 0x2000) && !(c == PL && g.swimming)) return 0;
	if (people) { Char *o = char_at(x + DX[d], y + DY[d]); if (o && o != c) return 0; }
	return 1;
}

void remove_collision(void) { for (u16 i = 0; i < row_of[map->h - 1] + map->w; i++) if (col[i] & 0x4000) col[i] = 0xFF; }

// Breadth first search from the goal back to the character; the path is stored two bits a step.
static u16 search(Char *c, s16 gx, s16 gy, u16 people)
{
	static const u8 back[4] = {1, 0, 3, 2};
	u8 *dir = scratch;                      // direction to take from each cell; 0xFF = not reached
	u16 *q = (u16 *)(scratch + 1600);
	u16 head = 0, tail = 0, w = map->w, start = row_of[c->y] + c->x;
	memset(dir, 0xFF, 1600);
	if (people) for (Char *o = chars; o < chars + MAX_CHARS; o++)
		if (o->used && o != c && (u16)o->x < w && (u16)o->y < map->h && !(o->x == gx && o->y == gy)) dir[row_of[o->y] + o->x] = 0xFE;
	q[tail++] = row_of[gy] + gx; dir[q[0]] = 0xFD;
	while (head < tail)
	{
		u16 at = q[head++];
		if (at == start) break;
		u16 y = at / w, x = at - row_of[y];
		u16 here = col[at];
		if ((here & 0x2000) && !(c == PL && g.swimming)) { if (head > 1) continue; }
		for (u16 d = 0; d < 4; d++)     // we come from the neighbour on side back[d], walking d
		{
			if (!(here >> d & 1)) continue;
			s16 nx = x - DX[d], ny = y - DY[d];
			if ((u16)nx >= w || (u16)ny >= map->h) continue;
			u16 n = row_of[ny] + nx;
			if (dir[n] != 0xFF) { if (n != start || dir[n] != 0xFE) continue; }
			if (!(col[n] >> (4 + d) & 1)) continue;
			dir[n] = d;
			q[tail++] = n;
		}
	}
	(void)back;
	if (dir[start] > 3) return 0;
	u16 k = 0, at = start;
	s16 x = c->x, y = c->y;
	while (dir[at] < 4 && k < 160)
	{
		u16 d = dir[at];
		c->path[k >> 2] = (c->path[k >> 2] & ~(3 << ((k & 3) * 2))) | d << ((k & 3) * 2);
		k++;
		x += DX[d]; y += DY[d]; at = row_of[y] + x;
	}
	c->path_n = k; c->path_i = 0; c->blocked = 0;
	return 1;
}

u16 path_make(Char *c, s16 x, s16 y)
{
	if ((u16)x >= map->w || (u16)y >= map->h) return 0;
	c->goal_x = x; c->goal_y = y; c->path_n = 0;
	if (c->x == x && c->y == y) return 1;
	if (search(c, x, y, 1) || search(c, x, y, 0)) return 1;
	return 0;
}

static void start_step(Char *c, u16 d)
{
	c->dir = d;
	c->moving = 16;
	c->x += DX[d]; c->y += DY[d];
	u16 n = cell_col(c->x, c->y);
	if (n & 0x1000) { c->hop = 1; if (c == PL) sfx(SFX_JUMP); }
}

static void char_step(Char *c)
{
	if (c->moving)
	{
		u16 s = min_(c->speed ? c->speed : 1, c->moving);
		c->moving -= s;
		c->px += DX[c->dir] * s; c->py += DY[c->dir] * s;
		c->step += s;
		if (c->hop) c->hop += s;
		if (c->moving) return;
		u16 n = cell_col(c->x, c->y);
		if (c == PL) { just_moved = 1; g.steps++; }
		if ((n & 0xF00) && !c->path_n)   // slides and ledges push on
		{
			u16 e = n >> 8 & 15, d = c->dir;
			if (!(e & (e - 1))) d = e == 1 ? 0 : e == 2 ? 1 : e == 4 ? 2 : 3;
			if (can_go(c, c->x, c->y, d, 1)) { start_step(c, d); return; }
		}
		if (c->hop) c->hop = 0;
	}
	if (c->path_i < c->path_n)
	{
		u16 d = c->path[c->path_i >> 2] >> ((c->path_i & 3) * 2) & 3;
		c->dir = d;
		if (can_go(c, c->x, c->y, d, c->blocked < 90) || c->blocked > 150) { c->blocked = 0; c->path_i++; start_step(c, d); if (c->path_i == c->path_n) c->path_n = c->path_i = 0; }
		else if (++c->blocked == 40) { if (!search(c, c->goal_x, c->goal_y, 1)) c->blocked = 41; }
		return;
	}
	if (c->wander && !c->locked)
	{
		if (c->wander_t) { c->wander_t--; return; }
		c->wander_t = c->wander + rnd(c->wander);
		u16 d = rnd(4);
		s16 x = c->x + DX[d], y = c->y + DY[d];
		if (c->bx0 != 255 && (x < c->bx0 || x > c->bx1 || y < c->by0 || y > c->by1)) { c->dir = d; return; }
		c->dir = d;
		if (!(x == PL->x && y == PL->y) && can_go(c, c->x, c->y, d, 1)) start_step(c, d);
	}
}

static void player_control(void)
{
	Char *c = PL;
	pressed_a = 0;
	if (c->moving || c->path_n) return;
	if (controls_locked || events_busy() || tp_on) { c->step = 0; return; }
	c->speed = (pad & BUTTON_B) ? 2 : 1;
	if (pad_new & (BUTTON_A | BUTTON_C)) { pressed_a = 1; return; }
	if (pad_new & BUTTON_START) { menu_open(); return; }
	u16 d = pad & BUTTON_UP ? 0 : pad & BUTTON_DOWN ? 1 : pad & BUTTON_LEFT ? 2 : pad & BUTTON_RIGHT ? 3 : 4;
	static u16 held;
	if (d == 4) { held = 0; return; }
	if (d != c->dir) { c->dir = d; held = 0; }
	if (++held < 5 && !(pad_new == 0 && held > 4) && c->step == 0) return;          // a short press only turns
	if (can_go(c, c->x, c->y, d, 1)) start_step(c, d);
	else { c->step = 0; }
}

// ---- drawing ---------------------------------------------------------------------------------------------------------
static void chars_draw(void)
{
	Char *order[MAX_CHARS];
	u16 n = 0;
	for (Char *c = chars; c < chars + MAX_CHARS; c++)
	{
		if (!c->used || c->hidden || !c->tile) continue;
		u16 i = n++;
		for (; i && order[i - 1]->py < c->py; i--) order[i] = order[i - 1];
		order[i] = c;
	}
	sprites_begin();
	if (grass_t)
	{
		u16 f = --grass_t < 7, k = grass_lut[map_id][0];
		sprite_add(grass_x * 16 - cam_x, grass_y * 16 - cam_y, SPRITE_SIZE(2, 2), TILE_ATTR_FULL(k, 0, 0, 0, T_GRASS + f * 4));
	}
	for (u16 i = 0; i < n; i++)
	{
		Char *c = order[i];
		const SpriteDef *d = &sprite_table[c->sprite];
		s16 x = c->px - cam_x, y = c->py - cam_y + 16 - d->h * 8;
		u16 a = TILE_ATTR_FULL(c == PL ? PAL3 : PAL2, 0, 0, 0, c->tile);
		if (c->hop) { u16 t = min_(c->hop, 32); y -= t < 16 ? t : 32 - t; }
		if (x <= -96 || x >= 320 || y <= -64 || y >= 224) continue;
		if (c->bubble) sprite_add(x, y - 14, SPRITE_SIZE(2, 2), TILE_ATTR_FULL(PAL3, 1, 0, 0, T_BUBBLE));
		if (d->frames > 1)
		{
			static const u8 walk[4] = {1, 0, 1, 2};
			u16 f = c->dir * 3 + ((c->moving || c->step) ? walk[c->step >> 3 & 3] : 1);
			if (!c->moving && !c->path_n && c != PL) { c->step = 0; f = c->dir * 3 + 1; }
			if (f != c->shown) frame_load(c, f);
			if (c->shown != 0xFFFF) sprite_add(x, y, SPRITE_SIZE(2, 4), a);
		}
		else
			for (u16 v = 0; v < d->h; v += 4) for (u16 u = 0; u < d->w; u += 4)
			{
				u16 w = min_(4, d->w - u), h = min_(4, d->h - v);
				sprite_add(x + u * 8, y + v * 8, SPRITE_SIZE(w, h), a);
				a += w * h;
			}
	}
	sprites_end();
}

void grass_step(void) { grass_t = 14; grass_x = PL->x; grass_y = PL->y; }

static void tiles_animate(void)
{
	const TileAnim *a = map->anims;
	for (u16 i = 0; i < map->n_anims && i < 64; i++, a++)
	{
		if (++anim_t[i] < a->ticks) continue;
		anim_t[i] = 0;
		if (++anim_f[i] >= a->frames) anim_f[i] = 0;
		DMA_queueDma(DMA_VRAM, (void *)(a->data + anim_f[i] * 8), a->tile * 32, 16, 2);
	}
}

// ---- frames ----------------------------------------------------------------------------------------------------------
void world_frame(void)                          // everything that moves; events decide what happens
{
	s16 x, y;
	just_moved = 0;
	for (Char *c = chars; c < chars + MAX_CHARS; c++) if (c->used) char_step(c);
	if (!PL->moving && !PL->path_n && !(pad & 15)) PL->step = 0;
	player_control();
	faces_x = PL->x + DX[PL->dir]; faces_y = PL->y + DY[PL->dir];
	if (!backdrop_shown())
	{
		camera_goal(&x, &y);
		if (cam_fixed == 2) cam_fixed = 1;
		scroll_to(x, y);
		tiles_animate();
		chars_draw();
	}
	clock_step();
}

static void map_tiles(void)
{
	tiles_load(T_MAP, map->tiles, map->n_tiles);
	for (u16 i = 0; i < map->n_anims; i++)
	{
		DMA_queueDma(DMA_VRAM, (void *)map->anims[i].data, map->anims[i].tile * 32, 16, 2);
		if ((i & 31) == 31) frame();
	}
	const u8 *l = grass_lut[map_id], *s = (const u8 *)grass_tiles;
	for (u16 i = 0; i < 256; i++) { u8 v = s[i], a = v >> 4, b = v & 15; scratch[i] = (a ? l[a] : 0) << 4 | (b ? l[b] : 0); }
	tiles_load(T_GRASS, scratch, 8);
}

void map_redraw(void)
{
	s16 x, y;
	sprites_begin(); sprites_end();
	window_rows(0);
	map_tiles();
	next_tile = T_CHARS; n_luts = 0;
	for (Char *c = chars; c < chars + MAX_CHARS; c++) { if (c->used) char_tiles(c); else c->tile = 0; }
	drawn_x = -1000;
	camera_goal(&x, &y);
	scroll_to(x, y);
	map_palette();
	for (u16 i = 0; i < 10; i++) { chars_draw(); frame(); }      // two characters a frame
}

void map_load(u16 id, u16 x, u16 y, u16 dir)
{
	map_id = id; map = &maps[id];
	for (u16 i = 0, n = 0; i < 64; i++, n += map->w) row_of[i] = n;
	memcpy(col, map->col, map->w * map->h * 2);
	memset(chars, 0, sizeof chars);
	memset(anim_t, 0, sizeof anim_t); memset(anim_f, 0, sizeof anim_f);
	npc_mon_clear();
	controls_locked = 0; cam_fixed = 0; grass_t = 0;
	Char *c = PL;
	c->used = 1; c->sprite = g.look; c->lut = 0xFF; c->dir = dir < 4 ? dir : g.dir;
	c->x = x; c->y = y; c->px = x * 16; c->py = y * 16; c->goal_x = -1;
	if (layer > 1) layer = 0;
	extern void backdrop_reset(void); backdrop_reset();
	g.swimming = !!(cell_col(x, y) & 0x2000);
	if (g.swimming) c->sprite = SPRITE_SWIMMER;
	game_hour = (u16)g.clock / 60;
	events_reset();
	map_redraw();
}

void world_hide(void) { fade_out(16); sprites_begin(); sprites_end(); }

u16 is_wall(s16 x, s16 y) { return !(cell_col(x, y) & 15); }
u16 water_at(s16 x, s16 y) { return cell_col(x, y) >> 13 & 1; }
