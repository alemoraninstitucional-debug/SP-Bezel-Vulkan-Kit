/* Preloaded into Flycast: muOS's SDL2 has no Vulkan. SDL is started without its video part (input and sound
 * work as usual) and the Vulkan picture goes straight to the screen through VK_KHR_display. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <fcntl.h>
#include <linux/fb.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <unistd.h>
#define VK_NO_PROTOTYPES
#include <vulkan/vulkan.h>

#define WINDOW_VULKAN 0x10000000u
typedef struct { unsigned format; int w, h, refresh_rate; void *driverdata; } mode_t2;

static int W, H;
/* RG28XX: the panel is on its side. Flycast sees the upright screen and libvkpost.so turns the picture */
static void upright(void)
{
	const char *e = getenv("VKPOST_TURN");
	int t = W;
	if (e && *e == '1' && W < H) {
		W = H;
		H = t;
	}
}
static void size(void)
{
	struct fb_var_screeninfo v;
	const char *e = getenv("VK_SCREEN");
	int fd;
	if (W)
		return;
	if (e && sscanf(e, "%dx%d", &W, &H) == 2 && W > 0 && H > 0)
		return;
	W = 720;
	H = 480;
	if ((fd = open("/dev/fb0", O_RDWR | O_CLOEXEC)) >= 0) {
		if (ioctl(fd, FBIOGET_VSCREENINFO, &v) == 0 && v.xres && v.yres) {
			W = v.xres;
			H = v.yres;
		}
		close(fd);
	}
	upright();
}
#define NEXT(ret, name, params) static ret (*next) params; if (!next) next = (ret (*) params)dlsym(RTLD_NEXT, name)

#define INIT_VIDEO 0x20u
#define INIT_EVENTS 0x4000u
static unsigned no_video(unsigned f) { return f & INIT_VIDEO ? (f & ~INIT_VIDEO) | INIT_EVENTS : f; }
int SDL_Init(unsigned f) { NEXT(int, "SDL_Init", (unsigned)); return next(no_video(f)); }
int SDL_InitSubSystem(unsigned f) { NEXT(int, "SDL_InitSubSystem", (unsigned)); return next(no_video(f)); }
unsigned SDL_WasInit(unsigned f)
{
	NEXT(unsigned, "SDL_WasInit", (unsigned));
	return next(f) | (!f || f & INIT_VIDEO ? INIT_VIDEO : 0);
}

static char window[256];	/* never handed to SDL as a window of its own: without video it refuses every window call */
void *SDL_CreateWindow(const char *t, int x, int y, int w, int h, unsigned f)
{
	(void)t; (void)x; (void)y; (void)w; (void)h; (void)f;
	size();
	return window;
}
void SDL_DestroyWindow(void *w) { (void)w; }
unsigned SDL_GetWindowFlags(void *w) { (void)w; return WINDOW_VULKAN | 0x1u | 0x4u | 0x200u; }	/* full screen, shown, focus */
int SDL_GetWindowDisplayIndex(void *w) { (void)w; return 0; }
int SDL_GetNumVideoDisplays(void) { return 1; }
void SDL_GetWindowPosition(void *w, int *x, int *y) { (void)w; if (x) *x = 0; if (y) *y = 0; }
int SDL_GetDisplayBounds(int i, int *r) { (void)i; size(); r[0] = r[1] = 0; r[2] = W; r[3] = H; return 0; }
int SDL_SetRelativeMouseMode(int on) { (void)on; return 0; }
int SDL_ShowCursor(int on) { (void)on; return 0; }
void SDL_GetWindowSize(void *w, int *x, int *y) { (void)w; size(); if (x) *x = W; if (y) *y = H; }
void SDL_Vulkan_GetDrawableSize(void *w, int *x, int *y) { SDL_GetWindowSize(w, x, y); }
int SDL_GetDesktopDisplayMode(int i, mode_t2 *m)
{
	(void)i;
	size();
	*m = (mode_t2){ 0x16362004u, W, H, 60, NULL };	/* ARGB8888 */
	return 0;
}
int SDL_GetDisplayMode(int i, int k, mode_t2 *m) { (void)k; return SDL_GetDesktopDisplayMode(i, m); }

static void *lib(void)
{
	static void *l;
	if (!l)
		l = dlopen("libvulkan.so.1", RTLD_NOW | RTLD_GLOBAL);
	return l;
}
int SDL_Vulkan_LoadLibrary(const char *p) { (void)p; return lib() ? 0 : -1; }
void SDL_Vulkan_UnloadLibrary(void) {}
void *SDL_Vulkan_GetVkGetInstanceProcAddr(void) { return lib() ? dlsym(lib(), "vkGetInstanceProcAddr") : NULL; }
int SDL_Vulkan_GetInstanceExtensions(void *w, unsigned *n, const char **names)
{
	(void)w;
	if (names) {
		if (*n < 2)
			return 0;
		names[0] = "VK_KHR_surface";
		names[1] = "VK_KHR_display";
	}
	*n = 2;
	return 1;
}

int SDL_Vulkan_CreateSurface(void *w, VkInstance in, VkSurfaceKHR *out)
{
	PFN_vkGetInstanceProcAddr g = (PFN_vkGetInstanceProcAddr)SDL_Vulkan_GetVkGetInstanceProcAddr();
	VkPhysicalDevice gpu;
	VkDisplayPropertiesKHR d;
	VkDisplayModePropertiesKHR m;
	VkDisplaySurfaceCreateInfoKHR ci = { .sType = VK_STRUCTURE_TYPE_DISPLAY_SURFACE_CREATE_INFO_KHR };
	uint32_t n = 1;
	VkResult r = VK_ERROR_INITIALIZATION_FAILED;
	(void)w;
#define F(f) PFN_##f f = g ? (PFN_##f)g(in, #f) : NULL; if (!f) goto fail
	{
		F(vkEnumeratePhysicalDevices);
		F(vkGetPhysicalDeviceDisplayPropertiesKHR);
		F(vkGetDisplayModePropertiesKHR);
		F(vkCreateDisplayPlaneSurfaceKHR);
		if ((r = vkEnumeratePhysicalDevices(in, &n, &gpu)) < 0 || !n)
			goto fail;
		n = 1;
		if ((r = vkGetPhysicalDeviceDisplayPropertiesKHR(gpu, &n, &d)) < 0 || !n)
			goto fail;
		n = 1;
		if ((r = vkGetDisplayModePropertiesKHR(gpu, d.display, &n, &m)) < 0 || !n)
			goto fail;
		ci.displayMode = m.displayMode;
		ci.transform = VK_SURFACE_TRANSFORM_IDENTITY_BIT_KHR;
		ci.globalAlpha = 1;
		ci.alphaMode = VK_DISPLAY_PLANE_ALPHA_OPAQUE_BIT_KHR;
		ci.imageExtent = m.parameters.visibleRegion;
		W = ci.imageExtent.width;
		H = ci.imageExtent.height;
		upright();
		if ((r = vkCreateDisplayPlaneSurfaceKHR(in, &ci, NULL, out)) == VK_SUCCESS) {
			fprintf(stderr, "[sdl2vk] screen %dx%d\n", W, H);
			return 1;
		}
	}
fail:
	fprintf(stderr, "[sdl2vk] no Vulkan screen (%d)\n", r);
	return 0;
}
