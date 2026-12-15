// Screen, palettes, window text and sprites.
#include "game.h"

u16 pad, pad_new, frame_count;
u16 pal_now[64], pal_goal[64];
u8 scratch[8192] __attribute__((aligned(4)));
static u16 win[28][40];
static u32 win_dirty;
static u16 pal_dirty, n_spr;
static u32 seed = 0x1234567;

void video_init(void)
{
	SYS_disableInts();
	VDP_setScreenWidth320();
	VDP_setPlaneSize(64, 32, FALSE);
	VDP_setBGBAddress(VB);
	VDP_setWindowAddress(VW);
	VDP_setBGAAddress(VA);
	VDP_setHScrollTableAddress(VH);
	VDP_setSpriteListAddress(VS);
	VDP_setScrollingMode(HSCROLL_PLANE, VSCROLL_PLANE);
	VDP_setBackgroundColor(0);
	VDP_setTextPalette(PAL3);
	DMA_setMaxTransferSize(0);
	DMA_setMaxQueueSize(80);
	JOY_setSupport(PORT_1, JOY_SUPPORT_6BTN);
	DMA_doVRamFill(0, 0xFFFF, 0, 1);
	VDP_waitDMACompletion();
	u32 *t = (u32 *)scratch;
	for (u16 c = 0; c < 16; c++) for (u16 i = 0; i < 8; i++) *t++ = c * 0x11111111;
	DMA_doDma(DMA_VRAM, scratch, 0, 256, 2);
	DMA_doDma(DMA_VRAM, (void *)font_tiles, T_FONT * 32, N_FONT * 16, 2);
	DMA_doDma(DMA_VRAM, (void *)frame_tiles, T_FRAME * 32, 9 * 16, 2);
	DMA_doDma(DMA_VRAM, (void *)bubble_tiles, T_BUBBLE * 32, 4 * 16, 2);
	SYS_enableInts();
	window_rows(0);
	sprites_begin();
	sprites_end();
}

void frame(void)
{
	if (pal_dirty) { pal_dirty = 0; DMA_queueDma(DMA_CRAM, pal_now, 0, 64, 2); }
	win_flush();
	SYS_doVBlankProcess();
	u16 p = JOY_readJoypad(JOY_1);
	pad_new = p & ~pad;
	pad = p;
	frame_count++;
	g.playtime++;
	seed += p + 1;
}

void wait_frames(u16 n) { while (n--) frame(); }

// ---- palettes --------------------------------------------------------------------------------------------------------
void pal_set(u16 from, const u16 *c, u16 n) { memcpy(pal_goal + from, c, n * 2); }
void pal_show(void) { memcpy(pal_now, pal_goal, 128); pal_dirty = 1; }

void pal_touch(void) { pal_dirty = 1; }

static void pal_mix(u16 k)      // k = 0 black .. 8 goal
{
	for (u16 i = 0; i < 64; i++)
	{
		u16 c = pal_goal[i];
		u16 r = ((c >> 1 & 7) * k) >> 3, gr = ((c >> 5 & 7) * k) >> 3, b = ((c >> 9 & 7) * k) >> 3;
		pal_now[i] = r << 1 | gr << 5 | b << 9;
	}
	pal_dirty = 1;
}

void fade_out(u16 ticks) { for (s16 k = 7; k >= 0; k--) { pal_mix(k); wait_frames(max_(1, ticks >> 3)); } }
void fade_in(u16 ticks) { for (s16 k = 1; k <= 8; k++) { pal_mix(k); wait_frames(max_(1, ticks >> 3)); } pal_show(); }

void plane_paper(void)          // plane B all white, behind the pictures of the menus
{
	u16 *p = (u16 *)scratch;
	for (u16 i = 0; i < 2048; i++) p[i] = UI_ATTR | (T_SOLID + WHITE_ - 1);
	DMA_queueDma(DMA_VRAM, scratch, VB, 2048, 2);
	frame();
	memset(scratch, 0, 4096);
	DMA_queueDma(DMA_VRAM, scratch, VA, 2048, 2);
	frame();
}

// ---- window plane ----------------------------------------------------------------------------------------------------
void win_put(u16 x, u16 y, u16 t) { win[y][x] = t; win_dirty |= 1L << y; }

void win_fill(u16 x, u16 y, u16 w, u16 h, u16 t)
{
	for (; h--; y++) { u16 *p = &win[y][x]; win_dirty |= 1L << y; for (u16 i = w; i--;) *p++ = t; }
}

void win_clear(u16 x, u16 y, u16 w, u16 h) { win_fill(x, y, w, h, UI_ATTR | (T_SOLID + WHITE_ - 1)); }

void win_box(u16 x, u16 y, u16 w, u16 h)
{
	const u16 f = UI_ATTR | T_FRAME;
	for (u16 j = 0; j < h; j++)
	{
		u16 r = f + (j == 0 ? 0 : j == h - 1 ? 6 : 3), *p = &win[y + j][x];
		win_dirty |= 1L << (y + j);
		*p++ = r;
		for (u16 i = w - 2; i--;) *p++ = r + 1;
		*p = r + 2;
	}
}

void win_text(u16 x, u16 y, const char *s)
{
	u16 *p = &win[y][x];
	win_dirty |= 1L << y;
	for (; *s && x < 40; s++, x++) *p++ = (UI_ATTR | T_FONT) + (u8)*s - 32;
}

void win_num(u16 x, u16 y, s32 n, u16 digits)
{
	char b[14], *e = put_num(b, n);
	s16 pad_ = digits - (e - b);
	while (pad_-- > 0) win_put(x++, y, (UI_ATTR | T_FONT));
	win_text(x, y, b);
}

void win_picture(u16 x, u16 y, u16 w, u16 h, u16 t)
{
	for (u16 i = 0; i < w; i++) for (u16 j = 0; j < h; j++) win_put(x + i, y + j, t++);
}

void win_flush(void)
{
	for (u16 y = 0; win_dirty; y++, win_dirty >>= 1)
		if (win_dirty & 1) DMA_queueDma(DMA_VRAM, win[y], VW + y * 128, 40, 2);
}

void window_rows(s16 rows)
{
	VDP_setWindowHPos(FALSE, 0);
	if (rows >= 0) VDP_setWindowVPos(FALSE, rows);
	else VDP_setWindowVPos(TRUE, 28 + rows);
}

void tiles_load(u16 tile, const void *data, u16 n)      // any amount, in pieces that fit one blank
{
	while (n)
	{
		u16 k = min_(n, 200);
		DMA_queueDma(DMA_VRAM, (void *)data, tile * 32, k * 16, 2);
		frame();
		data = (u8 *)data + k * 32; tile += k; n -= k;
	}
}

// ---- sprites ---------------------------------------------------------------------------------------------------------
void sprites_begin(void) { n_spr = 0; }

void sprite_add(s16 x, s16 y, u16 size, u16 attr)
{
	if (n_spr >= 79 || x <= -32 || x >= 320 || y <= -32 || y >= 224) return;
	VDPSprite *s = &vdpSpriteCache[n_spr++];
	s->y = y + 128;
	s->size = size;
	s->link = n_spr;
	s->attribut = attr;
	s->x = x + 128;
}

void sprites_end(void)
{
	if (!n_spr) { vdpSpriteCache[0].y = 0; vdpSpriteCache[0].x = 1; n_spr = 1; }
	vdpSpriteCache[n_spr - 1].link = 0;
	DMA_queueDma(DMA_VRAM, vdpSpriteCache, VS, n_spr * 4, 2);
}

// ---- chance ----------------------------------------------------------------------------------------------------------
void rnd_seed(void) { seed ^= ((u32)GET_HVCOUNTER << 13) + frame_count; }

u16 rnd(u16 n)
{
	seed ^= seed << 13; seed ^= seed >> 17; seed ^= seed << 5;
	return n ? ((u32)(u16)(seed >> 8) * n) >> 16 : 0;
}

void win_get(u16 x, u16 y, u16 w, u16 h, u16 *to) { for (; h--; y++) for (u16 i = 0; i < w; i++) *to++ = win[y][x + i]; }
void win_set(u16 x, u16 y, u16 w, u16 h, const u16 *from) { for (; h--; y++) for (u16 i = 0; i < w; i++) win_put(x + i, y, *from++); }
