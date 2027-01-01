/* Preloaded into the Vulkan emulators on HDMI only.
 * muOS resizes /dev/fb0 for the TV, but this kernel (sunxi 4.9) keeps two values of the console panel:
 *  - fix.line_length stays at 720 pixels: the driver writes every row at the wrong place;
 *  - the panel's timings: the driver announces a refresh that is not 60 Hz and RetroArch rejects the display.
 * Only what the program reads is corrected; nothing is changed in the kernel. */
#include <stdarg.h>
#include <linux/fb.h>
#include <sys/syscall.h>
#include <unistd.h>
#ifndef REAL
#define REAL(fd, req, arg) ((int)syscall(SYS_ioctl, fd, req, arg))
#endif

int ioctl(int fd, unsigned long req, ...)
{
	va_list ap;
	void *arg;
	int r;

	va_start(ap, req);
	arg = va_arg(ap, void *);
	va_end(ap);
	r = REAL(fd, req, arg);
	if (r != 0 || !arg)
		return r;

	if (req == FBIOGET_FSCREENINFO) {
		struct fb_fix_screeninfo *f = arg;
		struct fb_var_screeninfo v;
		if (REAL(fd, FBIOGET_VSCREENINFO, &v) == 0) {
			unsigned long line = (unsigned long)v.xres_virtual * v.bits_per_pixel / 8;
			if (line && line * v.yres <= f->smem_len)
				f->line_length = line;
		}
	} else if (req == FBIOGET_VSCREENINFO) {
		struct fb_var_screeninfo *v = arg;
		unsigned long long t = (unsigned long long)(v->xres + v->left_margin + v->right_margin + v->hsync_len) *
			(v->yres + v->upper_margin + v->lower_margin + v->vsync_len);
		if (t)
			v->pixclock = 1000000000000ULL / (60 * t);
	}
	return r;
}
