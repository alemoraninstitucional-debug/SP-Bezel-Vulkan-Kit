/* NAME_vulkan_libretro.so: runs the Vulkan renderer of a libretro core in a frontend without Vulkan (muOS's
 * Pickles, its RetroArch). The file's own name says which core of the same folder it loads (see cores[]); it gives it a private Vulkan device and
 * hands the finished picture to the frontend as an ordinary XRGB8888 frame. GPL-2.0-or-later. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <pthread.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>
#include <libretro.h>
#define VK_NO_PROTOTYPES
#include <libretro_vulkan.h>

#define KIT "/opt/muos/share/emulator/vulkan"
#define SLOTS 3

static void say(const char *f, ...)
{
	va_list a;
	va_start(a, f);
	fputs("[vkbridge] ", stderr);
	vfprintf(stderr, f, a);
	fputc('\n', stderr);
	va_end(a);
}

/* ---- the real core */
static const struct wrapped {
	const char *me, *real, *seed;		/* seed: script run before a game loads */
	const char *key, *value;		/* option that picks the Vulkan renderer */
	const char *defaults;			/* file with the starting values of its options, as RetroArch writes them */
} cores[] = {
	{ "mupen64plus_vulkan", "mupen64plus_pirry_libretro.so", KIT "/n64/seed.sh", NULL, NULL, KIT "/n64/defaults.opt" },
	{ "swanstation_vulkan", "swanstation_libretro.so", NULL, "swanstation_GPU_Renderer", "Vulkan", NULL },
}, *which = cores;
static void *core;
static void *sym(const char *n)
{
	if (!core) {
		char path[4096];
		Dl_info me;
		char *s;
		if (!dladdr((void *)sym, &me) || !me.dli_fname)
			return NULL;
		snprintf(path, sizeof path - 64, "%s", me.dli_fname);
		s = strrchr(path, '/');
		s = s ? s + 1 : path;
		for (unsigned i = 0; i < sizeof cores / sizeof *cores; i++)
			if (!strncmp(s, cores[i].me, strlen(cores[i].me)))
				which = &cores[i];
		strcpy(s, which->real);
		core = dlopen(path, RTLD_NOW | RTLD_LOCAL);
		if (!core) {
			say("%s", dlerror());
			return NULL;
		}
	}
	return dlsym(core, n);
}
#define FWD(ret, name, params, args, none) \
	RETRO_API ret name params { static ret (*f) params; if (!f) f = (ret (*) params)sym(#name); if (!f) none; return f args; }
#define FWV(name, params, args) \
	RETRO_API void name params { static void (*f) params; if (!f) f = (void (*) params)sym(#name); if (f) f args; }

FWV(retro_init, (void), ())
FWV(retro_deinit, (void), ())
FWD(unsigned, retro_api_version, (void), (), return RETRO_API_VERSION)
FWV(retro_get_system_info, (struct retro_system_info *i), (i))
FWV(retro_get_system_av_info, (struct retro_system_av_info *i), (i))
FWV(retro_set_audio_sample, (retro_audio_sample_t c), (c))
FWV(retro_set_audio_sample_batch, (retro_audio_sample_batch_t c), (c))
FWV(retro_set_input_poll, (retro_input_poll_t c), (c))
FWV(retro_set_input_state, (retro_input_state_t c), (c))
FWV(retro_set_controller_port_device, (unsigned p, unsigned d), (p, d))
FWV(retro_reset, (void), ())
FWV(retro_run, (void), ())
FWD(size_t, retro_serialize_size, (void), (), return 0)
FWD(bool, retro_serialize, (void *d, size_t n), (d, n), return false)
FWD(bool, retro_unserialize, (const void *d, size_t n), (d, n), return false)
FWV(retro_cheat_reset, (void), ())
FWV(retro_cheat_set, (unsigned i, bool e, const char *c), (i, e, c))
FWD(unsigned, retro_get_region, (void), (), return 0)
FWD(void *, retro_get_memory_data, (unsigned i), (i), return NULL)
FWD(size_t, retro_get_memory_size, (unsigned i), (i), return 0)

/* ---- Vulkan */
#define IFN(X) X(vkCreateDevice) X(vkEnumeratePhysicalDevices) X(vkGetPhysicalDeviceQueueFamilyProperties) \
	X(vkGetPhysicalDeviceMemoryProperties) X(vkGetPhysicalDeviceProperties) X(vkGetPhysicalDeviceFeatures) \
	X(vkGetDeviceProcAddr) X(vkDestroyInstance)
#define DFN(X) X(vkDestroyDevice) X(vkDeviceWaitIdle) X(vkGetDeviceQueue) X(vkQueueSubmit) X(vkCreateFence) X(vkDestroyFence) \
	X(vkWaitForFences) X(vkResetFences) X(vkCreateCommandPool) X(vkDestroyCommandPool) X(vkAllocateCommandBuffers) \
	X(vkBeginCommandBuffer) X(vkEndCommandBuffer) X(vkCmdPipelineBarrier) X(vkCmdCopyImageToBuffer) X(vkCreateBuffer) \
	X(vkDestroyBuffer) X(vkGetBufferMemoryRequirements) X(vkAllocateMemory) X(vkFreeMemory) X(vkBindBufferMemory) \
	X(vkMapMemory) X(vkInvalidateMappedMemoryRanges)
#define DECL(n) static PFN_##n n;
IFN(DECL)
DFN(DECL)
static PFN_vkGetInstanceProcAddr gipa;

struct slot {
	VkFence fence;
	VkCommandBuffer cmd;
	VkBuffer buf;
	VkDeviceMemory mem;
	VkDeviceSize size;
	void *map;
	unsigned w, h;
	VkFormat format;
	bool busy, frame;
};
static struct {
	VkInstance instance;
	VkPhysicalDevice gpu;
	VkDevice device;
	VkQueue queue;
	uint32_t family;
	VkCommandPool pool;
	VkPhysicalDeviceMemoryProperties mp;
	struct slot s[SLOTS];
	unsigned cur;
	bool coherent, ready, wanted, lost;
	pthread_mutex_t lock;
} V;

static struct retro_hw_render_callback hw;
static const struct retro_hw_render_context_negotiation_interface_vulkan *neg;
static struct retro_hw_render_interface_vulkan iface;
static const struct retro_vulkan_image *image;
static const VkSemaphore *waits;
static uint32_t nwaits, ncmds, capcmds;
static VkCommandBuffer *cmds;
static VkSemaphore signal_sem;

static void set_image(void *h, const struct retro_vulkan_image *i, uint32_t n, const VkSemaphore *s, uint32_t fam)
{
	(void)h; (void)fam;
	image = i;
	nwaits = n;
	waits = s;
}
static uint32_t sync_index(void *h) { (void)h; return V.cur; }
static uint32_t sync_mask(void *h) { (void)h; return (1u << SLOTS) - 1; }
static void set_cmds(void *h, uint32_t n, const VkCommandBuffer *c)
{
	(void)h;
	if (n + 1 > capcmds) {
		VkCommandBuffer *p = realloc(cmds, (n + 8) * sizeof *p);
		if (!p)
			return;
		cmds = p;
		capcmds = n + 8;
	}
	memcpy(cmds, c, n * sizeof *c);
	ncmds = n;
}
static void wait_slot(struct slot *s)
{
	if (s->busy && vkWaitForFences(V.device, 1, &s->fence, VK_TRUE, 2000000000ull) != VK_SUCCESS && !V.lost) {
		V.lost = true;
		say("the GPU did not finish a frame");
	}
	s->busy = false;
}
static void wait_sync(void *h) { (void)h; wait_slot(&V.s[V.cur]); }
static void lockq(void *h) { (void)h; pthread_mutex_lock(&V.lock); }
static void unlockq(void *h) { (void)h; pthread_mutex_unlock(&V.lock); }
static void set_signal(void *h, VkSemaphore s) { (void)h; signal_sem = s; }

static VkInstance make_instance(void *o, const VkInstanceCreateInfo *ci)
{
	PFN_vkCreateInstance f = (PFN_vkCreateInstance)gipa(NULL, "vkCreateInstance");
	VkInstance i = VK_NULL_HANDLE;
	VkResult r = f ? f(ci, NULL, &i) : VK_ERROR_INITIALIZATION_FAILED;
	(void)o;
	if (r != VK_SUCCESS)
		say("vkCreateInstance: %d", r);
	return r == VK_SUCCESS ? i : VK_NULL_HANDLE;
}
static VkDevice make_device(VkPhysicalDevice gpu, void *o, const VkDeviceCreateInfo *ci)
{
	VkDevice d = VK_NULL_HANDLE;
	VkResult r = vkCreateDevice(gpu, ci, NULL, &d);
	(void)o;
	if (r != VK_SUCCESS)
		say("vkCreateDevice: %d", r);
	return r == VK_SUCCESS ? d : VK_NULL_HANDLE;
}

static void vk_stop(void)
{
	unsigned i;
	if (V.device) {
		vkDeviceWaitIdle(V.device);
		if (V.ready && hw.context_destroy)
			hw.context_destroy();
		if (neg && neg->destroy_device)
			neg->destroy_device();
		vkDeviceWaitIdle(V.device);
		for (i = 0; i < SLOTS; i++) {
			struct slot *s = &V.s[i];
			if (s->fence) vkDestroyFence(V.device, s->fence, NULL);
			if (s->buf) vkDestroyBuffer(V.device, s->buf, NULL);
			if (s->mem) vkFreeMemory(V.device, s->mem, NULL);
		}
		if (V.pool) vkDestroyCommandPool(V.device, V.pool, NULL);
		vkDestroyDevice(V.device, NULL);
	}
	if (V.instance)
		vkDestroyInstance(V.instance, NULL);
	memset(&V, 0, sizeof V);
	image = NULL;
	nwaits = ncmds = 0;
	signal_sem = VK_NULL_HANDLE;
}

static bool vk_start(void)
{
	static const VkApplicationInfo plain = { VK_STRUCTURE_TYPE_APPLICATION_INFO, NULL, "Pickles", 0, "vkbridge", 0, VK_API_VERSION_1_1 };
	const VkApplicationInfo *app = neg && neg->get_application_info ? neg->get_application_info() : NULL;
	VkInstanceCreateInfo ii = { VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO };
	struct retro_vulkan_context c;
	VkPhysicalDeviceProperties pp;
	pthread_mutexattr_t ma;
	void *lib;
	uint32_t n = 1;
	unsigned i;
	bool ok = false;

	/* The driver needs the kit's libgbm; the loader finds it by name once it is loaded.
	   Without the kit's driver, the loader takes the one this muOS declares */
	if (!getenv("VK_DRIVER_FILES") && !getenv("VK_ICD_FILENAMES") && !access(KIT "/malisx2-0.8.1.json", R_OK)) {
		setenv("VK_DRIVER_FILES", KIT "/malisx2-0.8.1.json", 1);
		setenv("VK_ICD_FILENAMES", KIT "/malisx2-0.8.1.json", 1);
		if (!dlopen(KIT "/lib/libgbm.so.1", RTLD_NOW | RTLD_GLOBAL))
			say("%s", dlerror());
	}
	lib = dlopen("libvulkan.so.1", RTLD_NOW | RTLD_LOCAL);
	gipa = lib ? (PFN_vkGetInstanceProcAddr)dlsym(lib, "vkGetInstanceProcAddr") : NULL;
	if (!gipa) {
		say("no Vulkan loader");
		return false;
	}
	pthread_mutexattr_init(&ma);
	pthread_mutexattr_settype(&ma, PTHREAD_MUTEX_RECURSIVE);
	pthread_mutex_init(&V.lock, &ma);
	if (!app)
		app = &plain;
	ii.pApplicationInfo = app;
	V.instance = neg && neg->interface_version >= 2 && neg->create_instance ?
		neg->create_instance(gipa, app, make_instance, NULL) : make_instance(NULL, &ii);
	if (!V.instance)
		return false;
#define LOADI(n) if (!(n = (PFN_##n)gipa(V.instance, #n))) { say("no " #n); return false; }
	IFN(LOADI)
	if (vkEnumeratePhysicalDevices(V.instance, &n, &V.gpu) < 0 || !n) {
		say("no Vulkan GPU");
		return false;
	}
	memset(&c, 0, sizeof c);
	if (neg && neg->interface_version >= 2 && neg->create_device2)
		ok = neg->create_device2(&c, V.instance, V.gpu, VK_NULL_HANDLE, gipa, make_device, NULL);
	else if (neg && neg->create_device) {
		static const VkPhysicalDeviceFeatures none;
		ok = neg->create_device(&c, V.instance, V.gpu, VK_NULL_HANDLE, gipa, NULL, 0, NULL, 0, &none);
	}
	if (ok) {
		V.gpu = c.gpu;
		V.device = c.device;
		V.queue = c.queue;
		V.family = c.queue_family_index;
	} else {
		float prio = 1;
		VkQueueFamilyProperties q[16];
		VkPhysicalDeviceFeatures ft;
		VkDeviceQueueCreateInfo qi = { VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO };
		VkDeviceCreateInfo di = { VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO };
		n = 16;
		vkGetPhysicalDeviceQueueFamilyProperties(V.gpu, &n, q);
		for (i = 0; i < n && !(q[i].queueFlags & VK_QUEUE_GRAPHICS_BIT); i++) ;
		if (i == n)
			return false;
		V.family = i;
		qi.queueFamilyIndex = i;
		qi.queueCount = 1;
		qi.pQueuePriorities = &prio;
		vkGetPhysicalDeviceFeatures(V.gpu, &ft);
		di.queueCreateInfoCount = 1;
		di.pQueueCreateInfos = &qi;
		di.pEnabledFeatures = &ft;
		if (!(V.device = make_device(V.gpu, NULL, &di)))
			return false;
	}
#define LOADD(n) if (!(n = (PFN_##n)vkGetDeviceProcAddr(V.device, #n))) { say("no " #n); return false; }
	DFN(LOADD)
	if (!V.queue)
		vkGetDeviceQueue(V.device, V.family, 0, &V.queue);
	vkGetPhysicalDeviceMemoryProperties(V.gpu, &V.mp);
	vkGetPhysicalDeviceProperties(V.gpu, &pp);
	{
		VkCommandPoolCreateInfo pi = { VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO, NULL, VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT, V.family };
		VkCommandBufferAllocateInfo ai = { VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO };
		VkFenceCreateInfo fi = { VK_STRUCTURE_TYPE_FENCE_CREATE_INFO };
		if (vkCreateCommandPool(V.device, &pi, NULL, &V.pool) != VK_SUCCESS)
			return false;
		ai.commandPool = V.pool;
		ai.commandBufferCount = 1;
		for (i = 0; i < SLOTS; i++)
			if (vkAllocateCommandBuffers(V.device, &ai, &V.s[i].cmd) != VK_SUCCESS ||
			    vkCreateFence(V.device, &fi, NULL, &V.s[i].fence) != VK_SUCCESS)
				return false;
	}
	iface = (struct retro_hw_render_interface_vulkan){
		RETRO_HW_RENDER_INTERFACE_VULKAN, RETRO_HW_RENDER_INTERFACE_VULKAN_VERSION, &V,
		V.instance, V.gpu, V.device, vkGetDeviceProcAddr, gipa, V.queue, V.family,
		set_image, sync_index, sync_mask, set_cmds, wait_sync, lockq, unlockq, set_signal };
	say("%s, Vulkan %u.%u, device by %s", pp.deviceName, VK_VERSION_MAJOR(pp.apiVersion), VK_VERSION_MINOR(pp.apiVersion), ok ? "the core" : "the bridge");
	V.ready = true;
	if (hw.context_reset)
		hw.context_reset();
	return true;
}

static bool slot_memory(struct slot *s, VkDeviceSize need)
{
	static const VkMemoryPropertyFlags want[] = {
		VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_CACHED_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT,
		VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_CACHED_BIT,
		VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT };
	VkBufferCreateInfo bi = { VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO };
	VkMemoryAllocateInfo ai = { VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO };
	VkMemoryRequirements mr;
	unsigned k, t;

	if (s->size >= need)
		return true;
	if (s->buf) vkDestroyBuffer(V.device, s->buf, NULL);
	if (s->mem) vkFreeMemory(V.device, s->mem, NULL);
	s->buf = VK_NULL_HANDLE; s->mem = VK_NULL_HANDLE; s->size = 0;
	bi.size = need;
	bi.usage = VK_BUFFER_USAGE_TRANSFER_DST_BIT;
	if (vkCreateBuffer(V.device, &bi, NULL, &s->buf) != VK_SUCCESS)
		return false;
	vkGetBufferMemoryRequirements(V.device, s->buf, &mr);
	for (k = 0; k < 3; k++)
		for (t = 0; t < V.mp.memoryTypeCount; t++)
			if ((mr.memoryTypeBits >> t & 1) && (V.mp.memoryTypes[t].propertyFlags & want[k]) == want[k])
				goto found;
	return false;
found:
	V.coherent = V.mp.memoryTypes[t].propertyFlags & VK_MEMORY_PROPERTY_HOST_COHERENT_BIT;
	ai.allocationSize = mr.size;
	ai.memoryTypeIndex = t;
	if (vkAllocateMemory(V.device, &ai, NULL, &s->mem) != VK_SUCCESS ||
	    vkBindBufferMemory(V.device, s->buf, s->mem, 0) != VK_SUCCESS ||
	    vkMapMemory(V.device, s->mem, 0, VK_WHOLE_SIZE, 0, &s->map) != VK_SUCCESS)
		return false;
	s->size = need;
	return true;
}

static void record(struct slot *s, unsigned w, unsigned h)
{
	VkCommandBufferBeginInfo bi = { VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO, NULL, VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT, NULL };
	VkImageMemoryBarrier b = { VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER };
	VkBufferMemoryBarrier hb = { VK_STRUCTURE_TYPE_BUFFER_MEMORY_BARRIER };
	const VkImageSubresourceRange *r = &image->create_info.subresourceRange;
	bool general = image->image_layout == VK_IMAGE_LAYOUT_GENERAL;
	VkImageLayout src = general ? VK_IMAGE_LAYOUT_GENERAL : VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL;
	VkBufferImageCopy c = { 0 };

	vkBeginCommandBuffer(s->cmd, &bi);
	b.srcAccessMask = VK_ACCESS_MEMORY_WRITE_BIT;
	b.dstAccessMask = VK_ACCESS_TRANSFER_READ_BIT;
	b.oldLayout = image->image_layout;
	b.newLayout = src;
	b.srcQueueFamilyIndex = b.dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED;
	b.image = image->create_info.image;
	b.subresourceRange = *r;
	vkCmdPipelineBarrier(s->cmd, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, VK_PIPELINE_STAGE_TRANSFER_BIT, 0, 0, NULL, 0, NULL, 1, &b);
	c.imageSubresource.aspectMask = VK_IMAGE_ASPECT_COLOR_BIT;
	c.imageSubresource.mipLevel = r->baseMipLevel;
	c.imageSubresource.baseArrayLayer = r->baseArrayLayer;
	c.imageSubresource.layerCount = 1;
	c.imageExtent.width = w;
	c.imageExtent.height = h;
	c.imageExtent.depth = 1;
	vkCmdCopyImageToBuffer(s->cmd, image->create_info.image, src, s->buf, 1, &c);
	b.srcAccessMask = 0;
	b.dstAccessMask = VK_ACCESS_MEMORY_READ_BIT | VK_ACCESS_MEMORY_WRITE_BIT;
	b.oldLayout = src;
	b.newLayout = image->image_layout;
	hb.srcAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT;
	hb.dstAccessMask = VK_ACCESS_HOST_READ_BIT;
	hb.srcQueueFamilyIndex = hb.dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED;
	hb.buffer = s->buf;
	hb.size = VK_WHOLE_SIZE;
	vkCmdPipelineBarrier(s->cmd, VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT | VK_PIPELINE_STAGE_HOST_BIT,
		0, 0, NULL, 1, &hb, 1, &b);
	vkEndCommandBuffer(s->cmd);
	s->w = w;
	s->h = h;
	s->format = image->create_info.format;
}

/* ---- picture out */
static retro_video_refresh_t video;
static enum retro_pixel_format core_format = RETRO_PIXEL_FORMAT_0RGB1555;
static uint32_t *out;
static size_t out_size;

static uint32_t *out_buffer(size_t px)
{
	if (px > out_size) {
		free(out);
		out = malloc(px * 4);
		out_size = out ? px : 0;
	}
	return out;
}

/* The pictures the bridge can read, all of 4 bytes. Any other is refused before it is copied: it would come out
 * wrong, and one of 8 bytes would not fit in the slot. */
static bool readable(VkFormat f)
{
	static VkFormat told = VK_FORMAT_UNDEFINED;
	static bool said;
	switch (f) {
	case VK_FORMAT_R8G8B8A8_UNORM:
	case VK_FORMAT_R8G8B8A8_SRGB:
	case VK_FORMAT_A8B8G8R8_UNORM_PACK32:
	case VK_FORMAT_A8B8G8R8_SRGB_PACK32:
	case VK_FORMAT_B8G8R8A8_UNORM:
	case VK_FORMAT_B8G8R8A8_SRGB:
	case VK_FORMAT_A2B10G10R10_UNORM_PACK32:
		return true;
	default:
		if (!said || told != f)
			say("picture format %d is not supported: nothing to show", f);
		said = true;
		told = f;
		return false;
	}
}

static void deliver(struct slot *s)
{
	const uint32_t *in = s->map;
	size_t n = (size_t)s->w * s->h, i;
	uint32_t *o = out_buffer(n);

	s->frame = false;
	wait_slot(s);
	if (!o)
		return;
	if (!V.coherent) {
		VkMappedMemoryRange r = { VK_STRUCTURE_TYPE_MAPPED_MEMORY_RANGE, NULL, s->mem, 0, VK_WHOLE_SIZE };
		vkInvalidateMappedMemoryRanges(V.device, 1, &r);
	}
	switch (s->format) {
	case VK_FORMAT_B8G8R8A8_UNORM:
	case VK_FORMAT_B8G8R8A8_SRGB:
		memcpy(o, in, n * 4);
		break;
	case VK_FORMAT_A2B10G10R10_UNORM_PACK32:
		for (i = 0; i < n; i++)
			o[i] = (in[i] >> 2 & 0xff) << 16 | (in[i] >> 12 & 0xff) << 8 | (in[i] >> 22 & 0xff);
		break;
	default:	/* R8G8B8A8: readable() let no other through */
		for (i = 0; i < n; i++)
			o[i] = (in[i] & 0xff) << 16 | (in[i] & 0xff00) | (in[i] >> 16 & 0xff);
	}
	video(o, s->w, s->h, (size_t)s->w * 4);
}

static void refresh(const void *data, unsigned w, unsigned h, size_t pitch)
{
	struct slot *s = &V.s[V.cur], *old = NULL;
	bool frame = false;
	unsigned i;

	if (data && data != RETRO_HW_FRAME_BUFFER_VALID) {	/* a picture the core drew without the GPU */
		uint32_t *o;
		unsigned y, x;
		if (core_format == RETRO_PIXEL_FORMAT_XRGB8888) {
			video(data, w, h, pitch);
			return;
		}
		if (!(o = out_buffer((size_t)w * h)))
			return;
		for (y = 0; y < h; y++) {
			const uint16_t *p = (const uint16_t *)((const char *)data + y * pitch);
			for (x = 0; x < w; x++) {
				uint32_t v = p[x], r, g, b;
				if (core_format == RETRO_PIXEL_FORMAT_RGB565)
					r = v >> 11, g = v >> 5 & 63, g = g << 2 | g >> 4;
				else
					r = v >> 10 & 31, g = v >> 5 & 31, g = g << 3 | g >> 2;
				b = v & 31;
				o[y * w + x] = (r << 3 | r >> 2) << 16 | g << 8 | (b << 3 | b >> 2);
			}
		}
		video(o, w, h, (size_t)w * 4);
		return;
	}
	if (!V.ready || V.lost) {
		video(NULL, w, h, 0);
		return;
	}
	for (i = 0; i < SLOTS; i++)
		if (V.s[i].frame)
			old = &V.s[i];
	if (data && image && w && h && readable(image->create_info.format)) {
		if (slot_memory(s, (VkDeviceSize)w * h * 4)) {
			record(s, w, h);
			frame = true;
		} else if (!V.lost) {
			V.lost = true;
			say("no memory for the picture");
		}
	}
	if (frame || ncmds || signal_sem) {
		VkPipelineStageFlags st[16];
		VkSubmitInfo si = { VK_STRUCTURE_TYPE_SUBMIT_INFO };
		VkCommandBuffer one = s->cmd;
		if (frame && ncmds)
			cmds[ncmds++] = s->cmd;
		si.pCommandBuffers = ncmds ? cmds : &one;
		si.commandBufferCount = ncmds ? ncmds : frame;
		if (data && !ncmds && nwaits && nwaits <= 16) {
			for (i = 0; i < nwaits; i++)
				st[i] = VK_PIPELINE_STAGE_ALL_COMMANDS_BIT;
			si.waitSemaphoreCount = nwaits;
			si.pWaitSemaphores = waits;
			si.pWaitDstStageMask = st;
		}
		if (signal_sem) {
			si.signalSemaphoreCount = 1;
			si.pSignalSemaphores = &signal_sem;
		}
		vkResetFences(V.device, 1, &s->fence);
		pthread_mutex_lock(&V.lock);
		if (vkQueueSubmit(V.queue, 1, &si, s->fence) == VK_SUCCESS)
			s->busy = true;
		else {
			frame = false;
			if (!V.lost)
				say("vkQueueSubmit failed");
			V.lost = true;
		}
		pthread_mutex_unlock(&V.lock);
	}
	ncmds = 0;
	nwaits = 0;
	signal_sem = VK_NULL_HANDLE;
	s->frame = frame;
	/* The CPU goes on with the next frame while the GPU draws this one: it is shown on the next call */
	if (old)
		deliver(old);
	else
		video(NULL, w, h, 0);
	V.cur = (V.cur + 1) % SLOTS;
	wait_slot(&V.s[V.cur]);
}

/* ---- frontend side */
static retro_environment_t env;
static bool rgb32;

/* The frontend gets the core's options with our starting values; what the player chooses still wins */
static const char *default_for(const char *key, const char *was)
{
	static char *text;
	char want[256], *p, *e;
	if (!which->defaults || !key)
		return was;
	if (!text) {
		FILE *f = fopen(which->defaults, "r");
		size_t n;
		if (!f || !(text = calloc(1, 65536))) {
			if (f)
				fclose(f);
			say("no %s", which->defaults);
			text = text ? text : calloc(1, 1);
			return was;
		}
		text[0] = '\n';
		n = fread(text + 1, 1, 65534, f);
		text[n + 1] = 0;
		fclose(f);
	}
	snprintf(want, sizeof want, "\n%s = \"", key);
	if (!(p = strstr(text, want)))
		return was;
	p += strlen(want);
	return (e = strchr(p, '"')) ? strndup(p, e - p) : was;	/* kept: the frontend may hold on to it */
}
#define COPY_DEFS(name, type) \
	static type *name(const type *d) \
	{ \
		size_t n = 0, i; \
		type *c; \
		if (!d) \
			return NULL; \
		while (d[n].key) \
			n++; \
		if (!(c = malloc((n + 1) * sizeof *c))) \
			return (type *)d; \
		memcpy(c, d, (n + 1) * sizeof *c); \
		for (i = 0; i < n; i++) \
			c[i].default_value = default_for(c[i].key, c[i].default_value); \
		return c; \
	}
COPY_DEFS(defs1, struct retro_core_option_definition)
COPY_DEFS(defs2, struct retro_core_option_v2_definition)

static bool environment(unsigned cmd, void *data)
{
	switch (cmd) {
	case RETRO_ENVIRONMENT_GET_VARIABLE: {
		struct retro_variable *v = data;
		if (!which->key || !v || !v->key || strcmp(v->key, which->key))
			break;
		v->value = which->value;
		return true;
	}
	case RETRO_ENVIRONMENT_SET_CORE_OPTIONS:
		return which->defaults && data ? env(cmd, defs1(data)) : env(cmd, data);
	case RETRO_ENVIRONMENT_SET_CORE_OPTIONS_INTL: {
		struct retro_core_options_intl o;
		if (!which->defaults || !data)
			break;
		o = *(struct retro_core_options_intl *)data;
		o.us = defs1(o.us);
		o.local = defs1(o.local);
		return env(cmd, &o);
	}
	case RETRO_ENVIRONMENT_SET_CORE_OPTIONS_V2: {
		struct retro_core_options_v2 o;
		if (!which->defaults || !data)
			break;
		o = *(struct retro_core_options_v2 *)data;
		o.definitions = defs2(o.definitions);
		return env(cmd, &o);
	}
	case RETRO_ENVIRONMENT_SET_CORE_OPTIONS_V2_INTL: {
		struct retro_core_options_v2_intl o;
		struct retro_core_options_v2 us, local;
		if (!which->defaults || !data)
			break;
		o = *(struct retro_core_options_v2_intl *)data;
		if (o.us) {
			us = *o.us;
			us.definitions = defs2(us.definitions);
			o.us = &us;
		}
		if (o.local) {
			local = *o.local;
			local.definitions = defs2(local.definitions);
			o.local = &local;
		}
		return env(cmd, &o);
	}
	case RETRO_ENVIRONMENT_GET_PREFERRED_HW_RENDER:
		*(unsigned *)data = RETRO_HW_CONTEXT_VULKAN;
		return true;
	case RETRO_ENVIRONMENT_SET_HW_RENDER: {
		struct retro_hw_render_callback *c = data;
		if (c->context_type != RETRO_HW_CONTEXT_VULKAN)
			return false;
		hw = *c;
		V.wanted = true;
		return true;
	}
	case RETRO_ENVIRONMENT_SET_HW_RENDER_CONTEXT_NEGOTIATION_INTERFACE:
		if (((const struct retro_hw_render_context_negotiation_interface *)data)->interface_type != RETRO_HW_RENDER_CONTEXT_NEGOTIATION_INTERFACE_VULKAN)
			return false;
		neg = data;
		return true;
	case RETRO_ENVIRONMENT_GET_HW_RENDER_CONTEXT_NEGOTIATION_INTERFACE_SUPPORT: {
		struct retro_hw_render_context_negotiation_interface *i = data;
		i->interface_version = i->interface_type == RETRO_HW_RENDER_CONTEXT_NEGOTIATION_INTERFACE_VULKAN ? 2 : 0;
		return true;
	}
	case RETRO_ENVIRONMENT_GET_HW_RENDER_INTERFACE:
		if (!V.ready)
			return false;
		*(const struct retro_hw_render_interface_vulkan **)data = &iface;
		return true;
	case RETRO_ENVIRONMENT_SET_PIXEL_FORMAT:
		core_format = *(const enum retro_pixel_format *)data;
		return core_format <= RETRO_PIXEL_FORMAT_RGB565;
	}
	return env(cmd, data);
}

RETRO_API void retro_set_environment(retro_environment_t e)
{
	void (*f)(retro_environment_t) = (void (*)(retro_environment_t))sym("retro_set_environment");
	env = e;
	if (f)
		f(environment);
}
RETRO_API void retro_set_video_refresh(retro_video_refresh_t v)
{
	void (*f)(retro_video_refresh_t) = (void (*)(retro_video_refresh_t))sym("retro_set_video_refresh");
	video = v;
	if (f)
		f(refresh);
}

static bool begin(bool loaded)
{
	void (*stop)(void) = (void (*)(void))sym("retro_unload_game");
	if (!loaded || !V.wanted || V.ready)
		return loaded;
	if (vk_start())
		return true;
	vk_stop();
	if (stop)
		stop();
	return false;
}
static void prepare(void)
{
	enum retro_pixel_format x = RETRO_PIXEL_FORMAT_XRGB8888;
	pid_t p;
	if (!rgb32)
		rgb32 = env(RETRO_ENVIRONMENT_SET_PIXEL_FORMAT, &x);
	if (!which->seed)
		return;
	/* per-game values and shader lists for the BIOS folder */
	if ((p = fork()) == 0) {
		execl("/bin/sh", "sh", which->seed, (char *)NULL);
		_exit(127);
	}
	if (p > 0)
		waitpid(p, NULL, 0);
}
RETRO_API bool retro_load_game(const struct retro_game_info *g)
{
	bool (*f)(const struct retro_game_info *) = (bool (*)(const struct retro_game_info *))sym("retro_load_game");
	prepare();
	return f && begin(f(g));
}
RETRO_API bool retro_load_game_special(unsigned t, const struct retro_game_info *g, size_t n)
{
	bool (*f)(unsigned, const struct retro_game_info *, size_t) = (bool (*)(unsigned, const struct retro_game_info *, size_t))sym("retro_load_game_special");
	prepare();
	return f && begin(f(t, g, n));
}
RETRO_API void retro_unload_game(void)
{
	void (*f)(void) = (void (*)(void))sym("retro_unload_game");
	vk_stop();
	if (f)
		f();
}
