/* PC test of the picture formats in vkbridge.c, with a Vulkan made of stubs:
 * gcc -Iinclude tests/test_vkbridge.c -o /tmp/t -ldl -lpthread && /tmp/t */
#include "../src/vkbridge.c"

static unsigned copies, shown, empty;
static uint32_t first[2];
static uint32_t gpu[2] = { 0x11223344, 0xc0100401 };	/* what the "GPU" leaves in memory */

static VKAPI_ATTR VkResult VKAPI_CALL ok_begin(VkCommandBuffer c, const VkCommandBufferBeginInfo *i) { (void)c; (void)i; return VK_SUCCESS; }
static VKAPI_ATTR VkResult VKAPI_CALL ok_end(VkCommandBuffer c) { (void)c; return VK_SUCCESS; }
static VKAPI_ATTR void VKAPI_CALL no_barrier(VkCommandBuffer c, VkPipelineStageFlags a, VkPipelineStageFlags b, VkDependencyFlags d, uint32_t e,
	const VkMemoryBarrier *f, uint32_t g, const VkBufferMemoryBarrier *h, uint32_t i, const VkImageMemoryBarrier *j)
{ (void)c; (void)a; (void)b; (void)d; (void)e; (void)f; (void)g; (void)h; (void)i; (void)j; }
static VKAPI_ATTR void VKAPI_CALL copy(VkCommandBuffer c, VkImage i, VkImageLayout l, VkBuffer b, uint32_t n, const VkBufferImageCopy *r)
{ (void)c; (void)i; (void)l; (void)b; (void)n; (void)r; copies++; }
static VKAPI_ATTR VkResult VKAPI_CALL ok_fence(VkDevice d, uint32_t n, const VkFence *f) { (void)d; (void)n; (void)f; return VK_SUCCESS; }
static VKAPI_ATTR VkResult VKAPI_CALL ok_wait(VkDevice d, uint32_t n, const VkFence *f, VkBool32 a, uint64_t t) { (void)d; (void)n; (void)f; (void)a; (void)t; return VK_SUCCESS; }
static VKAPI_ATTR VkResult VKAPI_CALL ok_submit(VkQueue q, uint32_t n, const VkSubmitInfo *i, VkFence f) { (void)q; (void)n; (void)i; (void)f; return VK_SUCCESS; }
static void screen(const void *data, unsigned w, unsigned h, size_t pitch)
{
	(void)w; (void)h; (void)pitch;
	if (data) {
		shown++;
		memcpy(first, data, sizeof first);
	} else
		empty++;
}

static int run(const char *name, VkFormat f, int good, uint32_t a, uint32_t b)
{
	struct retro_vulkan_image im = { 0 };
	int fine;
	memset(&V, 0, sizeof V);
	V.ready = V.coherent = true;
	pthread_mutex_init(&V.lock, NULL);
	for (unsigned i = 0; i < SLOTS; i++) {
		V.s[i].map = gpu;
		V.s[i].size = sizeof gpu;
	}
	copies = shown = empty = 0;
	im.image_layout = VK_IMAGE_LAYOUT_GENERAL;
	im.create_info.format = f;
	for (unsigned i = 0; i < 3; i++) {
		image = &im;
		refresh(RETRO_HW_FRAME_BUFFER_VALID, 2, 1, 0);
	}
	if (good)
		fine = copies == 3 && shown == 2 && (first[0] & 0xffffff) == a && (first[1] & 0xffffff) == b;
	else
		fine = copies == 0 && shown == 0 && empty == 3 && !V.lost;
	printf("%-28s copies %u shown %u: %06x %06x %s\n", name, copies, shown, first[0] & 0xffffff, first[1] & 0xffffff, fine ? "ok" : "FAIL");
	return !fine;
}

int main(void)
{
	int bad = 0;
	vkBeginCommandBuffer = ok_begin; vkEndCommandBuffer = ok_end; vkCmdPipelineBarrier = no_barrier; vkCmdCopyImageToBuffer = copy;
	vkResetFences = ok_fence; vkWaitForFences = ok_wait; vkQueueSubmit = ok_submit; video = screen;
	bad += run("R8G8B8A8_UNORM", VK_FORMAT_R8G8B8A8_UNORM, 1, 0x443322, 0x010410);
	bad += run("R8G8B8A8_SRGB", VK_FORMAT_R8G8B8A8_SRGB, 1, 0x443322, 0x010410);
	bad += run("A8B8G8R8_UNORM_PACK32", VK_FORMAT_A8B8G8R8_UNORM_PACK32, 1, 0x443322, 0x010410);
	bad += run("A8B8G8R8_SRGB_PACK32", VK_FORMAT_A8B8G8R8_SRGB_PACK32, 1, 0x443322, 0x010410);
	bad += run("B8G8R8A8_UNORM", VK_FORMAT_B8G8R8A8_UNORM, 1, 0x223344, 0x100401);
	bad += run("B8G8R8A8_SRGB", VK_FORMAT_B8G8R8A8_SRGB, 1, 0x223344, 0x100401);
	bad += run("A2B10G10R10_UNORM_PACK32", VK_FORMAT_A2B10G10R10_UNORM_PACK32, 1, (0x11223344 >> 2 & 0xff) << 16 | (0x11223344 >> 12 & 0xff) << 8 | (0x11223344 >> 22 & 0xff),
		(0xc0100401u >> 2 & 0xff) << 16 | (0xc0100401u >> 12 & 0xff) << 8 | (0xc0100401u >> 22 & 0xff));
	bad += run("R16G16B16A16_SFLOAT (64 bit)", VK_FORMAT_R16G16B16A16_SFLOAT, 0, 0, 0);
	bad += run("R5G6B5_UNORM_PACK16", VK_FORMAT_R5G6B5_UNORM_PACK16, 0, 0, 0);
	bad += run("UNDEFINED", VK_FORMAT_UNDEFINED, 0, 0, 0);
	puts(bad ? "FAIL" : "OK");
	return bad != 0;
}
