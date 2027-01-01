/* Preloaded into PPSSPP on a console whose panel is mounted on its side (RG28XX): SDL measures 480x640 and
 * PPSSPP must lay everything out for 640x480. libvkpost.so turns the finished picture. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdint.h>

typedef struct { uint32_t display, format; int w, h; float density, refresh; int num, den; void *priv; } mode_t3;
#define NEXT(ret, name, params) static ret (*next) params; if (!next) next = (ret (*) params)dlsym(RTLD_NEXT, name)

const mode_t3 *SDL_GetCurrentDisplayMode(uint32_t d)
{
	static mode_t3 m;
	const mode_t3 *r;
	NEXT(const mode_t3 *, "SDL_GetCurrentDisplayMode", (uint32_t));
	r = next(d);
	if (!r || r->w >= r->h)
		return r;
	m = *r;
	m.w = r->h;
	m.h = r->w;
	return &m;
}
static void upright(int *w, int *h)
{
	int t;
	if (w && h && *w < *h) {
		t = *w;
		*w = *h;
		*h = t;
	}
}
_Bool SDL_GetWindowSize(void *win, int *w, int *h)
{
	NEXT(_Bool, "SDL_GetWindowSize", (void *, int *, int *));
	_Bool r = next(win, w, h);
	upright(w, h);
	return r;
}
_Bool SDL_GetWindowSizeInPixels(void *win, int *w, int *h)
{
	NEXT(_Bool, "SDL_GetWindowSizeInPixels", (void *, int *, int *));
	_Bool r = next(win, w, h);
	upright(w, h);
	return r;
}

/* The size also arrives as an event */
typedef struct { uint32_t type, reserved; uint64_t time; uint32_t window; int32_t w, h; } resize_t3;
#define WINDOW_RESIZED 0x206u
#define WINDOW_PIXEL_SIZE_CHANGED 0x207u
static _Bool seen(_Bool r, void *e)
{
	resize_t3 *z = e;
	if (r && z && (z->type == WINDOW_RESIZED || z->type == WINDOW_PIXEL_SIZE_CHANGED))
		upright(&z->w, &z->h);
	return r;
}
_Bool SDL_PollEvent(void *e)
{
	NEXT(_Bool, "SDL_PollEvent", (void *));
	return seen(next(e), e);
}
_Bool SDL_WaitEvent(void *e)
{
	NEXT(_Bool, "SDL_WaitEvent", (void *));
	return seen(next(e), e);
}
_Bool SDL_WaitEventTimeout(void *e, int32_t ms)
{
	NEXT(_Bool, "SDL_WaitEventTimeout", (void *, int32_t));
	return seen(next(e, ms), e);
}
