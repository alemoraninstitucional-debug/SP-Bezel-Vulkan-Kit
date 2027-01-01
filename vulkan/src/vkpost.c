/* Vulkan layer between an emulator and the screen: scales its 4:3 picture with FSR 1 and draws a frame around it.
 * The emulator gets a smaller "screen" made of our own images; each one is drawn on the real one when shown.
 * VKPOST_TURN=1: the panel is mounted on its side (RG28XX). The emulator sees the upright screen and the last
 * step draws it turned a quarter to the left, as muOS does. VKPOST_FSR=1 turns FSR on. VKPOST_FRAME is a file made by frame.py:
 * "VKPF", then uint32 width, height, picture x, y, w, h, then RGBA rows. GPL-2.0-or-later. */
#define _GNU_SOURCE
#include <pthread.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <vulkan/vulkan.h>
#include <vulkan/vk_layer.h>
#include "vkpost_spv.h"

#define EXPORT __attribute__((visibility("default")))
#define MAXIMG 8
#define say(...) (fputs("[vkpost] ", stderr), fprintf(stderr, __VA_ARGS__), fputc('\n', stderr))

#define DFN(X) X(vkDestroyDevice) X(vkGetDeviceQueue) X(vkCreateSwapchainKHR) X(vkDestroySwapchainKHR) X(vkGetSwapchainImagesKHR) \
	X(vkQueuePresentKHR) X(vkCreateImage) X(vkDestroyImage) X(vkGetImageMemoryRequirements) X(vkAllocateMemory) X(vkFreeMemory) \
	X(vkBindImageMemory) X(vkCreateImageView) X(vkDestroyImageView) X(vkCreateSampler) X(vkDestroySampler) X(vkCreateRenderPass) \
	X(vkDestroyRenderPass) X(vkCreateFramebuffer) X(vkDestroyFramebuffer) X(vkCreateShaderModule) X(vkDestroyShaderModule) \
	X(vkCreateDescriptorSetLayout) X(vkDestroyDescriptorSetLayout) X(vkCreatePipelineLayout) X(vkDestroyPipelineLayout) \
	X(vkCreateGraphicsPipelines) X(vkDestroyPipeline) X(vkCreateDescriptorPool) X(vkDestroyDescriptorPool) X(vkAllocateDescriptorSets) \
	X(vkUpdateDescriptorSets) X(vkCreateCommandPool) X(vkDestroyCommandPool) X(vkAllocateCommandBuffers) X(vkBeginCommandBuffer) \
	X(vkEndCommandBuffer) X(vkCmdPipelineBarrier) X(vkCmdCopyBufferToImage) X(vkCmdBeginRenderPass) X(vkCmdEndRenderPass) \
	X(vkCmdBindPipeline) X(vkCmdBindDescriptorSets) X(vkCmdPushConstants) X(vkCmdSetViewport) X(vkCmdSetScissor) X(vkCmdDraw) \
	X(vkCreateSemaphore) X(vkDestroySemaphore) X(vkCreateFence) X(vkDestroyFence) X(vkWaitForFences) X(vkResetFences) \
	X(vkQueueSubmit) X(vkDeviceWaitIdle) X(vkCreateBuffer) X(vkDestroyBuffer) X(vkGetBufferMemoryRequirements) X(vkBindBufferMemory) \
	X(vkMapMemory)
static struct {
#define M(n) PFN_##n n;
	DFN(M)
	PFN_vkGetDeviceProcAddr gdpa;
} d;
static struct {
	PFN_vkGetInstanceProcAddr gipa;
	PFN_vkDestroyInstance destroy;
	PFN_vkGetPhysicalDeviceSurfaceCapabilitiesKHR caps;
	PFN_vkGetPhysicalDeviceSurfaceCapabilities2KHR caps2;
	PFN_vkGetPhysicalDeviceMemoryProperties mem;
	PFN_vkGetDisplayModePropertiesKHR modes;
	PFN_vkCreateDisplayPlaneSurfaceKHR surface;
} in;
static VkDevice dev;
static VkPhysicalDeviceMemoryProperties mp;
static struct { VkQueue q; uint32_t family; } queues[16];
static unsigned nqueues;

struct img { VkImage i; VkDeviceMemory m; VkImageView v; };
static struct chain {
	VkSwapchainKHR sc;
	VkExtent2D real, app;
	VkRect2D pic;
	uint32_t n;
	VkImage screen[MAXIMG];
	VkImageView view[MAXIMG];
	VkFramebuffer fb[MAXIMG], midfb;
	struct img in[MAXIMG], mid, frame;
	VkDescriptorSet set[MAXIMG], midset, frameset;
	VkSampler linear, nearest;
	VkRenderPass rp, midrp;
	VkDescriptorSetLayout sl;
	VkPipelineLayout pl;
	VkPipeline easu, last, over;
	VkDescriptorPool dp;
	VkCommandPool cp;
	VkCommandBuffer cb[MAXIMG], up;
	VkSemaphore sem[MAXIMG];
	VkFence fence[MAXIMG];
	bool busy[MAXIMG], uploaded;
	VkBuffer buf;
	VkDeviceMemory bufm;
} c;

/* ---- settings */
static struct { bool ready, fsr, turn; uint32_t h[6]; unsigned char *px; } cfg;
static void settings(void)
{
	const char *e = getenv("VKPOST_FSR"), *f = getenv("VKPOST_FRAME");
	char id[4];
	FILE *fp;
	if (cfg.ready)
		return;
	cfg.ready = true;
	cfg.fsr = e && *e == '1';
	e = getenv("VKPOST_TURN");
	cfg.turn = e && *e == '1';
	if (!f || !*f || !(fp = fopen(f, "rb")))
		return;
	if (fread(id, 1, 4, fp) == 4 && !memcmp(id, "VKPF", 4) && fread(cfg.h, 4, 6, fp) == 6 &&
	    cfg.h[0] && cfg.h[0] <= 4096 && cfg.h[1] && cfg.h[1] <= 4096 && cfg.h[4] && cfg.h[5] &&
	    cfg.h[2] + cfg.h[4] <= cfg.h[0] && cfg.h[3] + cfg.h[5] <= cfg.h[1]) {
		size_t n = (size_t)cfg.h[0] * cfg.h[1] * 4;
		cfg.px = malloc(n);
		if (cfg.px && fread(cfg.px, 1, n, fp) != n) {
			free(cfg.px);
			cfg.px = NULL;
		}
	}
	fclose(fp);
	if (!cfg.px)
		say("cannot read the frame %s", f);
}
static bool framed(VkExtent2D s) { return cfg.px && cfg.h[0] == s.width && cfg.h[1] == s.height; }
static VkRect2D picture(VkExtent2D s)
{
	VkRect2D r;
	settings();
	if (framed(s))
		return (VkRect2D){ { cfg.h[2], cfg.h[3] }, { cfg.h[4], cfg.h[5] } };
	r.extent.height = s.height;
	r.extent.width = s.height * 4 / 3;
	if (r.extent.width > s.width) {
		r.extent.width = s.width;
		r.extent.height = s.width * 3 / 4;
	}
	r.offset.x = (s.width - r.extent.width) / 2;
	r.offset.y = (s.height - r.extent.height) / 2;
	return r;
}
/* The size the emulator draws at: the console's own 480 lines when FSR does the enlarging */
static VkExtent2D inner(VkExtent2D s)
{
	VkExtent2D e = picture(s).extent;
	if (cfg.fsr && e.height > 480)
		e = (VkExtent2D){ 640, 480 };
	return e;
}
static VkExtent2D screen_size;	/* upright */
static bool turned;
static VkExtent2D panel(VkExtent2D s) { return turned ? (VkExtent2D){ s.height, s.width } : s; }
static void shrink(VkSurfaceCapabilitiesKHR *k)
{
	if (k->currentExtent.width == UINT32_MAX || !k->currentExtent.width)
		return;
	settings();
	turned = cfg.turn && k->currentExtent.width < k->currentExtent.height;
	screen_size = panel(k->currentExtent);
	k->currentExtent = k->minImageExtent = k->maxImageExtent = inner(screen_size);
}
static VKAPI_ATTR VkResult VKAPI_CALL my_caps(VkPhysicalDevice g, VkSurfaceKHR s, VkSurfaceCapabilitiesKHR *k)
{
	VkResult r = in.caps(g, s, k);
	if (r == VK_SUCCESS)
		shrink(k);
	return r;
}
static VKAPI_ATTR VkResult VKAPI_CALL my_caps2(VkPhysicalDevice g, const VkPhysicalDeviceSurfaceInfo2KHR *i, VkSurfaceCapabilities2KHR *k)
{
	VkResult r = in.caps2(g, i, k);
	if (r == VK_SUCCESS)
		shrink(&k->surfaceCapabilities);
	return r;
}
/* PPSSPP looks for a display mode as big as its window: it gets the upright one, and the driver its own again */
static bool sideways;
static VKAPI_ATTR VkResult VKAPI_CALL my_modes(VkPhysicalDevice g, VkDisplayKHR s, uint32_t *n, VkDisplayModePropertiesKHR *m)
{
	VkResult r = in.modes(g, s, n, m);
	settings();
	for (uint32_t i = 0; cfg.turn && m && r >= 0 && i < *n; i++) {
		VkExtent2D *e = &m[i].parameters.visibleRegion;
		if (e->width < e->height) {
			*e = (VkExtent2D){ e->height, e->width };
			sideways = true;
		}
	}
	return r;
}
static VKAPI_ATTR VkResult VKAPI_CALL my_surface(VkInstance i, const VkDisplaySurfaceCreateInfoKHR *c, const VkAllocationCallbacks *a, VkSurfaceKHR *o)
{
	VkDisplaySurfaceCreateInfoKHR x = *c;
	if (sideways && x.imageExtent.width > x.imageExtent.height)
		x.imageExtent = (VkExtent2D){ c->imageExtent.height, c->imageExtent.width };
	return in.surface(i, &x, a, o);
}

/* ---- pictures */
static bool memory(VkMemoryRequirements q, VkMemoryPropertyFlags want, VkDeviceMemory *m)
{
	VkMemoryAllocateInfo a = { .sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, .allocationSize = q.size };
	for (int k = 0; k < 2; k++, want = want & VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT ? want : 0)
		for (a.memoryTypeIndex = 0; a.memoryTypeIndex < mp.memoryTypeCount; a.memoryTypeIndex++)
			if ((q.memoryTypeBits >> a.memoryTypeIndex & 1) &&
			    (mp.memoryTypes[a.memoryTypeIndex].propertyFlags & want) == want)
				return d.vkAllocateMemory(dev, &a, NULL, m) == VK_SUCCESS;
	return false;
}
static bool view(VkImage i, VkFormat f, VkImageView *v)
{
	VkImageViewCreateInfo ci = { .sType = VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO, .image = i, .viewType = VK_IMAGE_VIEW_TYPE_2D,
		.format = f, .subresourceRange = { VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1 } };
	return d.vkCreateImageView(dev, &ci, NULL, v) == VK_SUCCESS;
}
static bool image(struct img *o, VkExtent2D e, VkFormat f, VkImageUsageFlags u)
{
	VkImageCreateInfo ci = { .sType = VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO, .imageType = VK_IMAGE_TYPE_2D, .format = f,
		.extent = { e.width, e.height, 1 }, .mipLevels = 1, .arrayLayers = 1, .samples = VK_SAMPLE_COUNT_1_BIT,
		.tiling = VK_IMAGE_TILING_OPTIMAL, .usage = u };
	VkMemoryRequirements q;
	if (d.vkCreateImage(dev, &ci, NULL, &o->i) != VK_SUCCESS)
		return false;
	d.vkGetImageMemoryRequirements(dev, o->i, &q);
	return memory(q, VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT, &o->m) && d.vkBindImageMemory(dev, o->i, o->m, 0) == VK_SUCCESS &&
		view(o->i, f, &o->v);
}
static void drop(struct img *o)
{
	d.vkDestroyImageView(dev, o->v, NULL);
	d.vkDestroyImage(dev, o->i, NULL);
	d.vkFreeMemory(dev, o->m, NULL);
}

static void stop(void)
{
	if (!c.sc)
		return;
	d.vkDeviceWaitIdle(dev);
	for (uint32_t i = 0; i < MAXIMG; i++) {
		d.vkDestroyFramebuffer(dev, c.fb[i], NULL);
		d.vkDestroyImageView(dev, c.view[i], NULL);
		d.vkDestroySemaphore(dev, c.sem[i], NULL);
		d.vkDestroyFence(dev, c.fence[i], NULL);
		drop(&c.in[i]);
	}
	d.vkDestroyFramebuffer(dev, c.midfb, NULL);
	drop(&c.mid);
	drop(&c.frame);
	d.vkDestroyBuffer(dev, c.buf, NULL);
	d.vkFreeMemory(dev, c.bufm, NULL);
	d.vkDestroyPipeline(dev, c.easu, NULL);
	d.vkDestroyPipeline(dev, c.last, NULL);
	d.vkDestroyPipeline(dev, c.over, NULL);
	d.vkDestroyPipelineLayout(dev, c.pl, NULL);
	d.vkDestroyDescriptorSetLayout(dev, c.sl, NULL);
	d.vkDestroyDescriptorPool(dev, c.dp, NULL);
	d.vkDestroyCommandPool(dev, c.cp, NULL);
	d.vkDestroyRenderPass(dev, c.rp, NULL);
	d.vkDestroyRenderPass(dev, c.midrp, NULL);
	d.vkDestroySampler(dev, c.linear, NULL);
	d.vkDestroySampler(dev, c.nearest, NULL);
	memset(&c, 0, sizeof c);
}

static bool pass(VkFormat f, VkImageLayout end, VkAttachmentLoadOp load, VkRenderPass *o)
{
	VkAttachmentDescription a = { .format = f, .samples = 1, .loadOp = load, .storeOp = VK_ATTACHMENT_STORE_OP_STORE,
		.stencilLoadOp = VK_ATTACHMENT_LOAD_OP_DONT_CARE, .stencilStoreOp = VK_ATTACHMENT_STORE_OP_DONT_CARE, .finalLayout = end };
	VkAttachmentReference ref = { 0, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL };
	VkSubpassDescription s = { .colorAttachmentCount = 1, .pColorAttachments = &ref };
	VkSubpassDependency dep[2] = {
		{ VK_SUBPASS_EXTERNAL, 0, VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT, VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT,
		  0, VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT, 0 },
		{ 0, VK_SUBPASS_EXTERNAL, VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT, VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT,
		  VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT, VK_ACCESS_SHADER_READ_BIT, 0 } };
	VkRenderPassCreateInfo ci = { .sType = VK_STRUCTURE_TYPE_RENDER_PASS_CREATE_INFO, .attachmentCount = 1, .pAttachments = &a,
		.subpassCount = 1, .pSubpasses = &s, .dependencyCount = 2, .pDependencies = dep };
	return d.vkCreateRenderPass(dev, &ci, NULL, o) == VK_SUCCESS;
}
static VkShaderModule module(const uint32_t *w, size_t n)
{
	VkShaderModuleCreateInfo ci = { .sType = VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO, .codeSize = n, .pCode = w };
	VkShaderModule m = VK_NULL_HANDLE;
	d.vkCreateShaderModule(dev, &ci, NULL, &m);
	return m;
}
#define MODULE(a) module(a, sizeof a)
static bool pipeline(VkShaderModule v, VkShaderModule f, VkRenderPass rp, bool blend, VkPipeline *o)
{
	VkPipelineShaderStageCreateInfo st[2] = {
		{ .sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO, .stage = VK_SHADER_STAGE_VERTEX_BIT, .module = v, .pName = "main" },
		{ .sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO, .stage = VK_SHADER_STAGE_FRAGMENT_BIT, .module = f, .pName = "main" } };
	VkPipelineVertexInputStateCreateInfo vi = { .sType = VK_STRUCTURE_TYPE_PIPELINE_VERTEX_INPUT_STATE_CREATE_INFO };
	VkPipelineInputAssemblyStateCreateInfo ia = { .sType = VK_STRUCTURE_TYPE_PIPELINE_INPUT_ASSEMBLY_STATE_CREATE_INFO, .topology = VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST };
	VkPipelineViewportStateCreateInfo vp = { .sType = VK_STRUCTURE_TYPE_PIPELINE_VIEWPORT_STATE_CREATE_INFO, .viewportCount = 1, .scissorCount = 1 };
	VkPipelineRasterizationStateCreateInfo rs = { .sType = VK_STRUCTURE_TYPE_PIPELINE_RASTERIZATION_STATE_CREATE_INFO, .lineWidth = 1 };
	VkPipelineMultisampleStateCreateInfo ms = { .sType = VK_STRUCTURE_TYPE_PIPELINE_MULTISAMPLE_STATE_CREATE_INFO, .rasterizationSamples = 1 };
	VkPipelineColorBlendAttachmentState at = { blend, VK_BLEND_FACTOR_SRC_ALPHA, VK_BLEND_FACTOR_ONE_MINUS_SRC_ALPHA, VK_BLEND_OP_ADD,
		VK_BLEND_FACTOR_ONE, VK_BLEND_FACTOR_ONE, VK_BLEND_OP_ADD, 15 };
	VkPipelineColorBlendStateCreateInfo cb = { .sType = VK_STRUCTURE_TYPE_PIPELINE_COLOR_BLEND_STATE_CREATE_INFO, .attachmentCount = 1, .pAttachments = &at };
	VkDynamicState ds[2] = { VK_DYNAMIC_STATE_VIEWPORT, VK_DYNAMIC_STATE_SCISSOR };
	VkPipelineDynamicStateCreateInfo dy = { .sType = VK_STRUCTURE_TYPE_PIPELINE_DYNAMIC_STATE_CREATE_INFO, .dynamicStateCount = 2, .pDynamicStates = ds };
	VkGraphicsPipelineCreateInfo ci = { .sType = VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO, .stageCount = 2, .pStages = st, .pVertexInputState = &vi,
		.pInputAssemblyState = &ia, .pViewportState = &vp, .pRasterizationState = &rs, .pMultisampleState = &ms, .pColorBlendState = &cb,
		.pDynamicState = &dy, .layout = c.pl, .renderPass = rp };
	return d.vkCreateGraphicsPipelines(dev, VK_NULL_HANDLE, 1, &ci, NULL, o) == VK_SUCCESS;
}
static bool descriptor(VkImageView v, VkSampler s, VkDescriptorSet *o)
{
	VkDescriptorSetAllocateInfo a = { .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO, .descriptorPool = c.dp, .descriptorSetCount = 1, .pSetLayouts = &c.sl };
	VkDescriptorImageInfo ii = { s, v, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL };
	VkWriteDescriptorSet w = { .sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, .descriptorCount = 1, .descriptorType = VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, .pImageInfo = &ii };
	if (d.vkAllocateDescriptorSets(dev, &a, o) != VK_SUCCESS)
		return false;
	w.dstSet = *o;
	d.vkUpdateDescriptorSets(dev, 1, &w, 0, NULL);
	return true;
}
static bool framebuffer(VkRenderPass rp, VkImageView v, VkExtent2D e, VkFramebuffer *o)
{
	VkFramebufferCreateInfo ci = { .sType = VK_STRUCTURE_TYPE_FRAMEBUFFER_CREATE_INFO, .renderPass = rp, .attachmentCount = 1, .pAttachments = &v,
		.width = e.width, .height = e.height, .layers = 1 };
	return d.vkCreateFramebuffer(dev, &ci, NULL, o) == VK_SUCCESS;
}

static bool start(VkFormat fmt)
{
	VkSamplerCreateInfo sm = { .sType = VK_STRUCTURE_TYPE_SAMPLER_CREATE_INFO, .addressModeU = VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE,
		.addressModeV = VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE, .addressModeW = VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE };
	VkDescriptorSetLayoutBinding b = { 0, VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, 1, VK_SHADER_STAGE_FRAGMENT_BIT, NULL };
	VkDescriptorSetLayoutCreateInfo sl = { .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO, .bindingCount = 1, .pBindings = &b };
	VkPushConstantRange pr = { VK_SHADER_STAGE_FRAGMENT_BIT, 0, 20 };
	VkPipelineLayoutCreateInfo pl = { .sType = VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO, .setLayoutCount = 1, .pSetLayouts = &c.sl,
		.pushConstantRangeCount = 1, .pPushConstantRanges = &pr };
	VkDescriptorPoolSize ps = { VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, MAXIMG + 2 };
	VkDescriptorPoolCreateInfo dp = { .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO, .maxSets = MAXIMG + 2, .poolSizeCount = 1, .pPoolSizes = &ps };
	VkShaderModule v, e, r, k;
	bool scaled = c.app.width != c.pic.extent.width || c.app.height != c.pic.extent.height, two = cfg.fsr && scaled, ok;

#define TRY(x) do { if (!(x)) { say("failed: %s", #x); return false; } } while (0)
	TRY(d.vkCreateSampler(dev, &sm, NULL, &c.nearest) == VK_SUCCESS);
	sm.magFilter = sm.minFilter = VK_FILTER_LINEAR;
	TRY(d.vkCreateSampler(dev, &sm, NULL, &c.linear) == VK_SUCCESS);
	TRY(d.vkCreateDescriptorSetLayout(dev, &sl, NULL, &c.sl) == VK_SUCCESS);
	TRY(d.vkCreatePipelineLayout(dev, &pl, NULL, &c.pl) == VK_SUCCESS);
	TRY(d.vkCreateDescriptorPool(dev, &dp, NULL, &c.dp) == VK_SUCCESS);
	TRY(pass(fmt, VK_IMAGE_LAYOUT_PRESENT_SRC_KHR, VK_ATTACHMENT_LOAD_OP_CLEAR, &c.rp));
	v = MODULE(spv_vert); e = MODULE(spv_easu); r = MODULE(spv_rcas); k = MODULE(spv_copy);
	ok = v && e && r && k && pipeline(v, cfg.fsr ? r : k, c.rp, false, &c.last) && pipeline(v, k, c.rp, true, &c.over);
	if (ok && two)
		ok = pass(VK_FORMAT_R8G8B8A8_UNORM, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL, VK_ATTACHMENT_LOAD_OP_DONT_CARE, &c.midrp) &&
			pipeline(v, e, c.midrp, false, &c.easu) &&
			image(&c.mid, c.pic.extent, VK_FORMAT_R8G8B8A8_UNORM, VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | VK_IMAGE_USAGE_SAMPLED_BIT) &&
			framebuffer(c.midrp, c.mid.v, c.pic.extent, &c.midfb) && descriptor(c.mid.v, c.nearest, &c.midset);
	d.vkDestroyShaderModule(dev, v, NULL);
	d.vkDestroyShaderModule(dev, e, NULL);
	d.vkDestroyShaderModule(dev, r, NULL);
	d.vkDestroyShaderModule(dev, k, NULL);
	TRY(ok);
	for (uint32_t i = 0; i < c.n; i++) {
		VkSemaphoreCreateInfo si = { .sType = VK_STRUCTURE_TYPE_SEMAPHORE_CREATE_INFO };
		VkFenceCreateInfo fi = { .sType = VK_STRUCTURE_TYPE_FENCE_CREATE_INFO };
		TRY(image(&c.in[i], c.app, fmt, VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | VK_IMAGE_USAGE_SAMPLED_BIT |
			VK_IMAGE_USAGE_TRANSFER_SRC_BIT | VK_IMAGE_USAGE_TRANSFER_DST_BIT));
		TRY(descriptor(c.in[i].v, c.linear, &c.set[i]));
		TRY(view(c.screen[i], fmt, &c.view[i]) && framebuffer(c.rp, c.view[i], panel(c.real), &c.fb[i]));
		TRY(d.vkCreateSemaphore(dev, &si, NULL, &c.sem[i]) == VK_SUCCESS && d.vkCreateFence(dev, &fi, NULL, &c.fence[i]) == VK_SUCCESS);
	}
	if (framed(c.real)) {
		VkBufferCreateInfo bi = { .sType = VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO, .size = (VkDeviceSize)c.real.width * c.real.height * 4,
			.usage = VK_BUFFER_USAGE_TRANSFER_SRC_BIT };
		VkMemoryRequirements q;
		void *map;
		TRY(d.vkCreateBuffer(dev, &bi, NULL, &c.buf) == VK_SUCCESS);
		d.vkGetBufferMemoryRequirements(dev, c.buf, &q);
		TRY(memory(q, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT, &c.bufm));
		TRY(d.vkBindBufferMemory(dev, c.buf, c.bufm, 0) == VK_SUCCESS && d.vkMapMemory(dev, c.bufm, 0, VK_WHOLE_SIZE, 0, &map) == VK_SUCCESS);
		memcpy(map, cfg.px, bi.size);
		TRY(image(&c.frame, c.real, VK_FORMAT_R8G8B8A8_UNORM, VK_IMAGE_USAGE_SAMPLED_BIT | VK_IMAGE_USAGE_TRANSFER_DST_BIT));
		TRY(descriptor(c.frame.v, c.nearest, &c.frameset));
	}
	say("screen %ux%u, game %ux%u at %d,%d %ux%u, FSR %s, frame %s%s", c.real.width, c.real.height, c.app.width, c.app.height,
		c.pic.offset.x, c.pic.offset.y, c.pic.extent.width, c.pic.extent.height, cfg.fsr ? two ? "yes" : "sharpening only" : "no", c.buf ? "yes" : "no", turned ? ", turned" : "");
	return true;
}

static VKAPI_ATTR VkResult VKAPI_CALL my_create(VkDevice dv, const VkSwapchainCreateInfoKHR *i, const VkAllocationCallbacks *a, VkSwapchainKHR *o)
{
	VkSwapchainCreateInfoKHR x = *i;
	VkSwapchainKHR old = i->oldSwapchain;
	VkExtent2D want = inner(screen_size);
	VkResult r;
	if (c.sc) {
		/* its swapchain is the application's to destroy */
		stop();
	}
	if (!screen_size.width || i->imageExtent.width != want.width || i->imageExtent.height != want.height || i->imageArrayLayers != 1) {
		say("unexpected size %ux%u: shown as it is", i->imageExtent.width, i->imageExtent.height);
		return d.vkCreateSwapchainKHR(dv, i, a, o);
	}
	x.imageExtent = panel(screen_size);
	x.oldSwapchain = old;
	x.imageUsage = VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT;
	r = d.vkCreateSwapchainKHR(dv, &x, a, o);
	if (r != VK_SUCCESS)
		return r;
	c.sc = *o;
	c.real = screen_size;
	c.app = want;
	c.pic = picture(screen_size);
	c.n = MAXIMG;
	if (d.vkGetSwapchainImagesKHR(dv, *o, &c.n, c.screen) != VK_SUCCESS || !start(i->imageFormat)) {
		stop();
		d.vkDestroySwapchainKHR(dv, *o, a);
		*o = VK_NULL_HANDLE;
		return VK_ERROR_INITIALIZATION_FAILED;
	}
	return VK_SUCCESS;
}
static VKAPI_ATTR void VKAPI_CALL my_destroy(VkDevice dv, VkSwapchainKHR s, const VkAllocationCallbacks *a)
{
	if (s && s == c.sc)
		stop();
	d.vkDestroySwapchainKHR(dv, s, a);
}
static VKAPI_ATTR VkResult VKAPI_CALL my_images(VkDevice dv, VkSwapchainKHR s, uint32_t *n, VkImage *o)
{
	uint32_t k;
	if (s != c.sc)
		return d.vkGetSwapchainImagesKHR(dv, s, n, o);
	if (!o) {
		*n = c.n;
		return VK_SUCCESS;
	}
	k = *n < c.n ? *n : c.n;
	for (uint32_t i = 0; i < k; i++)
		o[i] = c.in[i].i;
	*n = k;
	return k < c.n ? VK_INCOMPLETE : VK_SUCCESS;
}

static void barrier(VkCommandBuffer cb, VkImage i, VkImageLayout a, VkImageLayout b, VkAccessFlags sa, VkAccessFlags da, VkPipelineStageFlags ss, VkPipelineStageFlags ds)
{
	VkImageMemoryBarrier m = { .sType = VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER, .srcAccessMask = sa, .dstAccessMask = da, .oldLayout = a, .newLayout = b,
		.srcQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED, .dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED, .image = i,
		.subresourceRange = { VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1 } };
	d.vkCmdPipelineBarrier(cb, ss, ds, 0, 0, NULL, 0, NULL, 1, &m);
}
static void quad(VkCommandBuffer cb, VkPipeline p, VkDescriptorSet s, VkRect2D r, bool turn)
{
	float pc[5] = { r.offset.x, r.offset.y, r.extent.width, r.extent.height, turn ? c.real.width : 0 };
	VkViewport v = { 0, 0, 0, 0, 0, 1 };
	if (turn)
		r = (VkRect2D){ { r.offset.y, c.real.width - r.offset.x - r.extent.width }, panel(r.extent) };
	v.x = r.offset.x;
	v.y = r.offset.y;
	v.width = r.extent.width;
	v.height = r.extent.height;
	d.vkCmdBindPipeline(cb, VK_PIPELINE_BIND_POINT_GRAPHICS, p);
	d.vkCmdSetViewport(cb, 0, 1, &v);
	d.vkCmdSetScissor(cb, 0, 1, &r);
	d.vkCmdPushConstants(cb, c.pl, VK_SHADER_STAGE_FRAGMENT_BIT, 0, sizeof pc, pc);
	d.vkCmdBindDescriptorSets(cb, VK_PIPELINE_BIND_POINT_GRAPHICS, c.pl, 0, 1, &s, 0, NULL);
	d.vkCmdDraw(cb, 3, 1, 0, 0);
}

static VkResult draw(VkQueue q, uint32_t i, uint32_t nw, const VkSemaphore *w)
{
	VkCommandBufferBeginInfo bi = { .sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO, .flags = VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT };
	VkClearValue black = { .color = { .float32 = { 0, 0, 0, 1 } } };
	VkRenderPassBeginInfo rb = { .sType = VK_STRUCTURE_TYPE_RENDER_PASS_BEGIN_INFO };
	VkPipelineStageFlags st[16];
	VkSubmitInfo si = { .sType = VK_STRUCTURE_TYPE_SUBMIT_INFO, .waitSemaphoreCount = nw, .pWaitSemaphores = w, .pWaitDstStageMask = st,
		.commandBufferCount = 1, .signalSemaphoreCount = 1, .pSignalSemaphores = &c.sem[i] };
	VkCommandBuffer cb;
	VkResult r;

	if (nw > 16)
		return VK_ERROR_INITIALIZATION_FAILED;
	if (!c.cp) {
		VkCommandPoolCreateInfo pi = { .sType = VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO, .flags = VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT };
		VkCommandBufferAllocateInfo ai = { .sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO, .commandBufferCount = MAXIMG };
		for (unsigned k = 0; k < nqueues; k++)
			if (queues[k].q == q)
				pi.queueFamilyIndex = queues[k].family;
		if ((r = d.vkCreateCommandPool(dev, &pi, NULL, &c.cp)) != VK_SUCCESS)
			return r;
		ai.commandPool = c.cp;
		if ((r = d.vkAllocateCommandBuffers(dev, &ai, c.cb)) != VK_SUCCESS)
			return r;
		for (unsigned k = 0; k < MAXIMG; k++)
			*(void **)c.cb[k] = *(void **)dev;	/* what the loader does for the application's */
	}
	if (c.busy[i]) {
		if ((r = d.vkWaitForFences(dev, 1, &c.fence[i], VK_TRUE, 2000000000ull)) != VK_SUCCESS)
			return r == VK_TIMEOUT ? VK_ERROR_DEVICE_LOST : r;
		d.vkResetFences(dev, 1, &c.fence[i]);
		c.busy[i] = false;
	}
	cb = c.cb[i];
	d.vkBeginCommandBuffer(cb, &bi);
	if (c.buf && !c.uploaded) {
		VkBufferImageCopy k = { .imageSubresource = { VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1 }, .imageExtent = { c.real.width, c.real.height, 1 } };
		barrier(cb, c.frame.i, VK_IMAGE_LAYOUT_UNDEFINED, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 0, VK_ACCESS_TRANSFER_WRITE_BIT,
			VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT, VK_PIPELINE_STAGE_TRANSFER_BIT);
		d.vkCmdCopyBufferToImage(cb, c.buf, c.frame.i, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1, &k);
		barrier(cb, c.frame.i, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL, VK_ACCESS_TRANSFER_WRITE_BIT,
			VK_ACCESS_SHADER_READ_BIT, VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT);
		c.uploaded = true;
	}
	/* the emulator leaves its picture ready "to be shown" */
	barrier(cb, c.in[i].i, VK_IMAGE_LAYOUT_PRESENT_SRC_KHR, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL, VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT | VK_ACCESS_TRANSFER_WRITE_BIT,
		VK_ACCESS_SHADER_READ_BIT, VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT | VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT);
	if (c.easu) {
		VkRect2D all = { { 0, 0 }, c.pic.extent };
		rb.renderPass = c.midrp;
		rb.framebuffer = c.midfb;
		rb.renderArea = all;
		d.vkCmdBeginRenderPass(cb, &rb, VK_SUBPASS_CONTENTS_INLINE);
		quad(cb, c.easu, c.set[i], all, false);
		d.vkCmdEndRenderPass(cb);
	}
	rb.renderPass = c.rp;
	rb.framebuffer = c.fb[i];
	rb.renderArea = (VkRect2D){ { 0, 0 }, panel(c.real) };
	rb.clearValueCount = 1;
	rb.pClearValues = &black;
	d.vkCmdBeginRenderPass(cb, &rb, VK_SUBPASS_CONTENTS_INLINE);
	quad(cb, c.last, c.easu ? c.midset : c.set[i], c.pic, turned);
	if (c.buf)
		quad(cb, c.over, c.frameset, (VkRect2D){ { 0, 0 }, c.real }, turned);
	d.vkCmdEndRenderPass(cb);
	/* and it may draw on it again without saying what it held */
	barrier(cb, c.in[i].i, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL, VK_IMAGE_LAYOUT_PRESENT_SRC_KHR, 0, 0,
		VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT, VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT);
	if ((r = d.vkEndCommandBuffer(cb)) != VK_SUCCESS)
		return r;
	for (uint32_t k = 0; k < nw; k++)
		st[k] = VK_PIPELINE_STAGE_ALL_COMMANDS_BIT;
	si.pCommandBuffers = &cb;
	r = d.vkQueueSubmit(q, 1, &si, c.fence[i]);
	c.busy[i] = r == VK_SUCCESS;
	return r;
}
static VKAPI_ATTR VkResult VKAPI_CALL my_present(VkQueue q, const VkPresentInfoKHR *p)
{
	VkPresentInfoKHR x = *p;
	VkResult r;
	if (p->swapchainCount != 1 || p->pSwapchains[0] != c.sc)
		return d.vkQueuePresentKHR(q, p);
	r = draw(q, p->pImageIndices[0], p->waitSemaphoreCount, p->pWaitSemaphores);
	if (r != VK_SUCCESS) {
		say("cannot draw: %d", r);
		return r;
	}
	x.waitSemaphoreCount = 1;
	x.pWaitSemaphores = &c.sem[p->pImageIndices[0]];
	return d.vkQueuePresentKHR(q, &x);
}
static VKAPI_ATTR void VKAPI_CALL my_queue(VkDevice dv, uint32_t f, uint32_t i, VkQueue *q)
{
	d.vkGetDeviceQueue(dv, f, i, q);
	if (nqueues < 16) {
		queues[nqueues].q = *q;
		queues[nqueues++].family = f;
	}
}

/* ---- layer */
static VKAPI_ATTR VkResult VKAPI_CALL my_instance(const VkInstanceCreateInfo *i, const VkAllocationCallbacks *a, VkInstance *o)
{
	VkLayerInstanceCreateInfo *l = (VkLayerInstanceCreateInfo *)i->pNext;
	PFN_vkCreateInstance next;
	VkResult r;
	while (l && !(l->sType == VK_STRUCTURE_TYPE_LOADER_INSTANCE_CREATE_INFO && l->function == VK_LAYER_LINK_INFO))
		l = (VkLayerInstanceCreateInfo *)l->pNext;
	if (!l)
		return VK_ERROR_INITIALIZATION_FAILED;
	in.gipa = l->u.pLayerInfo->pfnNextGetInstanceProcAddr;
	l->u.pLayerInfo = l->u.pLayerInfo->pNext;
	next = (PFN_vkCreateInstance)in.gipa(NULL, "vkCreateInstance");
	if (!next || (r = next(i, a, o)) != VK_SUCCESS)
		return next ? r : VK_ERROR_INITIALIZATION_FAILED;
	in.destroy = (PFN_vkDestroyInstance)in.gipa(*o, "vkDestroyInstance");
	in.caps = (PFN_vkGetPhysicalDeviceSurfaceCapabilitiesKHR)in.gipa(*o, "vkGetPhysicalDeviceSurfaceCapabilitiesKHR");
	in.caps2 = (PFN_vkGetPhysicalDeviceSurfaceCapabilities2KHR)in.gipa(*o, "vkGetPhysicalDeviceSurfaceCapabilities2KHR");
	in.modes = (PFN_vkGetDisplayModePropertiesKHR)in.gipa(*o, "vkGetDisplayModePropertiesKHR");
	in.surface = (PFN_vkCreateDisplayPlaneSurfaceKHR)in.gipa(*o, "vkCreateDisplayPlaneSurfaceKHR");
	in.mem = (PFN_vkGetPhysicalDeviceMemoryProperties)in.gipa(*o, "vkGetPhysicalDeviceMemoryProperties");
	return VK_SUCCESS;
}
static VKAPI_ATTR VkResult VKAPI_CALL my_device(VkPhysicalDevice g, const VkDeviceCreateInfo *i, const VkAllocationCallbacks *a, VkDevice *o)
{
	VkLayerDeviceCreateInfo *l = (VkLayerDeviceCreateInfo *)i->pNext;
	PFN_vkCreateDevice next;
	PFN_vkGetInstanceProcAddr gi;
	VkResult r;
	while (l && !(l->sType == VK_STRUCTURE_TYPE_LOADER_DEVICE_CREATE_INFO && l->function == VK_LAYER_LINK_INFO))
		l = (VkLayerDeviceCreateInfo *)l->pNext;
	if (!l)
		return VK_ERROR_INITIALIZATION_FAILED;
	gi = l->u.pLayerInfo->pfnNextGetInstanceProcAddr;
	d.gdpa = l->u.pLayerInfo->pfnNextGetDeviceProcAddr;
	l->u.pLayerInfo = l->u.pLayerInfo->pNext;
	next = (PFN_vkCreateDevice)gi(NULL, "vkCreateDevice");
	if (!next || (r = next(g, i, a, o)) != VK_SUCCESS)
		return next ? r : VK_ERROR_INITIALIZATION_FAILED;
	dev = *o;
	nqueues = 0;
	in.mem(g, &mp);
#define L(n) d.n = (PFN_##n)d.gdpa(dev, #n);
	DFN(L)
	return VK_SUCCESS;
}
static VKAPI_ATTR void VKAPI_CALL my_nodevice(VkDevice dv, const VkAllocationCallbacks *a)
{
	if (dv == dev) {
		stop();
		dev = VK_NULL_HANDLE;
	}
	d.vkDestroyDevice(dv, a);
}

static VKAPI_ATTR PFN_vkVoidFunction VKAPI_CALL my_gdpa(VkDevice dv, const char *n);
static VKAPI_ATTR PFN_vkVoidFunction VKAPI_CALL my_gipa(VkInstance i, const char *n);
#define IS(s, f) if (!strcmp(n, s)) return (PFN_vkVoidFunction)f
static PFN_vkVoidFunction device_fn(const char *n)
{
	IS("vkGetDeviceProcAddr", my_gdpa);
	IS("vkDestroyDevice", my_nodevice);
	IS("vkGetDeviceQueue", my_queue);
	IS("vkCreateSwapchainKHR", my_create);
	IS("vkDestroySwapchainKHR", my_destroy);
	IS("vkGetSwapchainImagesKHR", my_images);
	IS("vkQueuePresentKHR", my_present);
	return NULL;
}
static VKAPI_ATTR PFN_vkVoidFunction VKAPI_CALL my_gdpa(VkDevice dv, const char *n)
{
	PFN_vkVoidFunction f = device_fn(n);
	return f ? f : d.gdpa(dv, n);
}
static VKAPI_ATTR PFN_vkVoidFunction VKAPI_CALL my_gipa(VkInstance i, const char *n)
{
	PFN_vkVoidFunction f = device_fn(n);
	if (f)
		return f;
	IS("vkGetInstanceProcAddr", my_gipa);
	IS("vkCreateInstance", my_instance);
	IS("vkCreateDevice", my_device);
	if (!in.gipa || !i)
		return NULL;
	if (!strcmp(n, "vkGetPhysicalDeviceSurfaceCapabilitiesKHR") && in.caps)
		return (PFN_vkVoidFunction)my_caps;
	if (!strcmp(n, "vkGetPhysicalDeviceSurfaceCapabilities2KHR") && in.caps2)
		return (PFN_vkVoidFunction)my_caps2;
	if (!strcmp(n, "vkGetDisplayModePropertiesKHR") && in.modes)
		return (PFN_vkVoidFunction)my_modes;
	if (!strcmp(n, "vkCreateDisplayPlaneSurfaceKHR") && in.surface)
		return (PFN_vkVoidFunction)my_surface;
	return in.gipa(i, n);
}
EXPORT VKAPI_ATTR VkResult VKAPI_CALL vkNegotiateLoaderLayerInterfaceVersion(VkNegotiateLayerInterface *v)
{
	if (v->loaderLayerInterfaceVersion > 2)
		v->loaderLayerInterfaceVersion = 2;
	v->pfnGetInstanceProcAddr = my_gipa;
	v->pfnGetDeviceProcAddr = my_gdpa;
	v->pfnGetPhysicalDeviceProcAddr = NULL;
	return VK_SUCCESS;
}
