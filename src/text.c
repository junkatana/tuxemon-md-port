// Text formatting, conversations, lists and the name keyboard.
#include "game.h"

const char *txt_arg[8];
Dialog dlg;
u16 ui_overlay;                         // lists are drawn over the world instead of in the window
static char page[1200] __attribute__((aligned(4)));

char *put_num(char *o, s32 n)
{
	char b[12]; u16 k = 0;
	if (n < 0) { *o++ = '-'; n = -n; }
	if (n < 65536) { u16 m = n; do { b[k++] = '0' + m % 10; m /= 10; } while (m); }
	else do { b[k++] = '0' + n % 10; n /= 10; } while (n);
	while (k) *o++ = b[--k];
	*o = 0;
	return o;
}

const char *num_(s32 n) { static char b[4][14]; static u16 i; i = (i + 1) & 3; put_num(b[i], n); return b[i]; }

char *format(char *o, const u8 *s)
{
	u8 c;
	while ((c = *s++))
	{
		const char *t = NULL; const u8 *u = NULL;
		if (c == 10 || c >= 32) { *o++ = c; continue; }
		switch (c)
		{
		case 1: t = g.name; break;
		case 3: {
			u16 v = (s[0] - 1) * 200 + s[1] - 1; s += 2; v = g.vars[v];
			if (v & 0x4000) o = put_num(o, (s16)(v & 0x3FFF) - 0x2000); else u = TEXT(value_text[v & 0x3FFF].text);
			break; }
		case 4: u = TEXT(map->name); break;
		case 5: u = TEXT(map->desc); break;
		case 6: case 7: case 8: case 9: u = TEXT(map->side[c - 6]); break;
		case 11: o = put_num(o, g.day + 1); break;
		case 12: *o++ = '$'; o = put_num(o, g.money); break;
		case 13: t = mon_name(&g.party[0]); break;
		case 14: t = txt_arg[*s++ - 1]; if (!t) t = ""; break;
		}
		if (t) while (*t) *o++ = *t++;
		if (u) o = format(o, u);
	}
	*o = 0;
	return o;
}

const char *fmt(u16 text)
{
	static char b[3][300]; static u16 i;
	if (++i > 2) i = 0;
	format(b[i], TEXT(text));
	return b[i];
}

// ---- conversations ---------------------------------------------------------------------------------------------------
#define COLS 38
#define ROWS 3
#define BOX_H 7

static void dlg_clear(void)
{
	u16 y = dlg.top ? 0 : 28 - BOX_H;
	win_box(0, y, 40, BOX_H);
	dlg.lines = 0; dlg.pos = 0; dlg.shown = 0;
}

void dialog_text(u16 top)               // page[] already holds the text
{
	dlg.line = page; dlg.open = 1; dlg.top = top; dlg.wait = 0;
	dlg_clear();
	window_rows(top ? BOX_H : -BOX_H);
}

void dialog_open(u16 text, u16 top) { format(page, TEXT(text)); dialog_text(top); }

static u16 word_len(const char *s) { u16 n = 0; while (*s > 32 || *s < 0) { s++; n++; } return n; }

u16 dialog_step(void)
{
	u16 y = dlg.top ? 1 : 28 - BOX_H + 1;
	if (dlg.wait)                           // waiting for a button
	{
		win_put(37, y + 5 - (dlg.top ? 0 : 0), (frame_count & 16) ? UI_ATTR | (T_FONT + CH_MORE - 32) : UI_ATTR | (T_FRAME + 7));
		if (!(pad_new & (BUTTON_A | BUTTON_C | BUTTON_B | BUTTON_START))) return 0;
		sfx(SFX_MOVE);
		dlg.wait = 0;
		while (*dlg.line == ' ' || *dlg.line == 10) dlg.line++;
		if (!*dlg.line) { dlg.open = 0; return 1; }
		dlg_clear();
		return 0;
	}
	u16 n = (pad & (BUTTON_A | BUTTON_C)) && dlg.shown > 12 ? 40 : 2;
	if (pad_new & BUTTON_B) n = 200;
	while (n--)
	{
		char c = *dlg.line;
		if (c == 32 && dlg.pos == 0) { dlg.line++; continue; }
		if (!c || c == 10) { dlg.wait = 1; break; }
		if (c == 32 ? dlg.pos >= COLS : (dlg.pos && dlg.line[-1] == 32 && dlg.pos + word_len(dlg.line) > COLS) || dlg.pos >= COLS)
		{
			if (dlg.lines + 1 == ROWS) { dlg.wait = 1; break; }
			dlg.lines++; dlg.pos = 0;
			continue;
		}
		win_put(1 + dlg.pos, y + dlg.lines * 2, (UI_ATTR | T_FONT) + (u8)c - 32);
		dlg.line++; dlg.pos++; dlg.shown++;
	}
	return 0;
}

static void run(void)
{
	while (!dialog_step()) frame();
	frame();
}

void dialog(u16 text) { dialog_open(text, 0); run(); }
void message(const char *s) { strcpy(page, s); dialog_text(0); run(); }

u16 ui_state;                           // which screen is waiting for the player (read by the tests)

// ---- lists -----------------------------------------------------------------------------------------------------------
s16 choose(u16 n, const u16 *texts, s16 x, s16 y, u16 can_cancel, s16 cur)
{
	u16 w = 0, vis = min_(n, 9), top = 0;
	for (u16 i = 0; i < n; i++) w = max_(w, strlen(fmt(texts[i])));
	w = min_(w + 4, 40);
	u16 h = vis * 2 + 1;
	if (x < 0) x = 40 - w;
	if (y < 0) y = 28 - BOX_H - h;
	if (y < 0) y = 0;
	static u16 keep[20][40];
	extern void win_get(u16 x, u16 y, u16 w, u16 h, u16 *to), win_set(u16 x, u16 y, u16 w, u16 h, const u16 *from);
	win_get(x, y, w, h, keep[0]);
	win_box(x, y, w, h);
	u16 draw = 1;
	ui_state = UI_LIST;
	while (1)
	{
		if (cur < top) { top = cur; draw = 1; }
		if (cur >= top + vis) { top = cur - vis + 1; draw = 1; }
		if (draw)
		{
			for (u16 i = 0; i < vis; i++)
			{
				win_clear(x + 1, y + 1 + i * 2, w - 2, 1);
				win_text(x + 2, y + 1 + i * 2, fmt(texts[top + i]));
				if (top + i == cur) win_put(x + 1, y + 1 + i * 2, (UI_ATTR | T_FONT) + CH_CURSOR - 32);
			}
			draw = 0;
			if (ui_overlay) overlay_show(x, y, w, h);
		}
		frame();
		if (pad_new & BUTTON_UP) { cur = cur ? cur - 1 : n - 1; draw = 1; }
		if (pad_new & BUTTON_DOWN) { cur = cur + 1 < n ? cur + 1 : 0; draw = 1; }
		if (draw) sfx(SFX_MOVE);
		if (pad_new & (BUTTON_A | BUTTON_C | BUTTON_START)) { sfx(SFX_OK); break; }
		if (can_cancel && (pad_new & BUTTON_B)) { sfx(SFX_BACK); cur = -1; break; }
	}
	win_set(x, y, w, h, keep[0]);
	if (ui_overlay) overlay_hide();
	ui_state = UI_NONE;
	frame();
	return cur;
}

s16 choose_yes(void)
{
	static const u16 t[] = {T_yes, T_no};
	return choose(2, t, -1, -1, 1, 0) == 0;
}

// ---- names -----------------------------------------------------------------------------------------------------------
void keyboard(char *name, u16 prompt, const char *initial)
{
	static const char keys[5][27] = {"ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz", "0123456789.,!?'-\215\220\201\222\223\224\225\226\227\221", "", ""};
	char b[NAME_LEN + 1];
	u16 x = 0, y = 0, n;
	strncpy(b, initial, NAME_LEN); b[NAME_LEN] = 0; n = strlen(b);
	win_clear(0, 0, 40, 28);
	window_rows(28);
	win_box(1, 1, 38, 5); win_box(1, 7, 38, 13);
	win_text(3, 2, fmt(prompt));
	for (u16 j = 0; j < 3; j++) for (u16 i = 0; i < 13; i++)
	{
		char q[2] = {keys[j][i], 0}; win_text(4 + i * 2, 8 + j * 2, q);
		q[0] = keys[j][i + 13]; win_text(4 + i * 2, 14 + j * 2, q);
	}
	ui_state = UI_KEYS;
	win_text(32, 8, "OK"); win_text(32, 10, "DEL");
	win_text(3, 22, fmt(T_x_key_help1)); win_text(3, 24, fmt(T_x_key_help2));
	while (1)
	{
		win_clear(3, 4, 20, 1);
		win_text(3, 4, b);
		if (frame_count & 16) win_text(3 + n, 4, "_");
		u16 cx = x < 13 ? 3 + x * 2 : 31, cy = 8 + y * 2;
		win_put(cx, cy, (UI_ATTR | T_FONT) + CH_CURSOR - 32);
		frame();
		u16 ox = cx, oy = cy;
		if (pad_new & BUTTON_LEFT) x = x ? x - 1 : 13;
		if (pad_new & BUTTON_RIGHT) x = x < 13 ? x + 1 : 0;
		if (pad_new & BUTTON_UP) y = y ? y - 1 : 5;
		if (pad_new & BUTTON_DOWN) y = y < 5 ? y + 1 : 0;
		if (x == 13 && y > 1) y = (pad_new & BUTTON_UP) ? 1 : 0;
		if (pad_new & 0xF) sfx(SFX_MOVE);
		win_put(ox, oy, UI_ATTR | (T_SOLID + WHITE_ - 1));
		u16 del = pad_new & BUTTON_B, ok = pad_new & BUTTON_START;
		if (pad_new & (BUTTON_A | BUTTON_C))
		{
			if (x == 13) { if (y == 0) ok = 1; else del = 1; }
			else
			{
				char c = keys[y % 3][x + (y > 2 ? 13 : 0)];
				if (c && n < NAME_LEN) { b[n++] = c; b[n] = 0; sfx(SFX_OK); }
			}
		}
		if (del && n) { b[--n] = 0; sfx(SFX_BACK); }
		while (n && b[n - 1] == ' ' && ok) b[--n] = 0;
		if (ok && n) break;
	}
	sfx(SFX_OK);
	ui_state = UI_NONE;
	strcpy(name, b);
	win_clear(0, 0, 40, 28);
}
