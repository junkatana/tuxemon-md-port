// Music and effects through the XGM2 driver: songs use FM, PSG and PCM channel 1 (drums); effects share PCM channels 2 and 3.
#include "game.h"

extern const struct { const u8 *data; u32 size, half; } sfx_table[];
extern const u8 *const song_table[];
extern const u16 cry_table[];
static u16 now, side;

void sound_init(void) { XGM2_loadDriver(TRUE); now = 0; }

void music(u16 s)                               // 0 = silence
{
	if (s == now) return;
	now = s;
	if (!s || s > N_SONGS) { XGM2_stop(); return; }
	XGM2_setLoopNumber(s == TUNE_VICTORY || s == TUNE_DEFEAT ? 0 : -1);
	XGM2_play(song_table[s - 1]);
}

void sfx(u16 n)
{
	u16 ch = SOUND_PCM_CH2;
	if (n >= N_SFX) return;
	if (n > SFX_BUMP)                       // the small sounds of the menus always use channel 2
	{
		if (XGM2_isPlayingPCM(SOUND_PCM_CH3_MSK)) side ^= 1; else side = 1;
		ch = side ? SOUND_PCM_CH3 : SOUND_PCM_CH2;
	}
	XGM2_playPCMEx(sfx_table[n].data, sfx_table[n].size, ch, 8, sfx_table[n].half, FALSE);
}

void cry(u16 mon) { if (cry_table[mon]) sfx(cry_table[mon]); }
