/* muOS has no libgbm. malisx2 only calls it on systems with a DRM display, which the H700 kernel lacks. */
#include <stddef.h>
void *gbm_create_device(int fd) { return NULL; }
void gbm_device_destroy(void *d) {}
void *gbm_bo_create(void *d, unsigned w, unsigned h, unsigned f, unsigned u) { return NULL; }
void gbm_bo_destroy(void *b) {}
unsigned gbm_bo_get_stride(void *b) { return 0; }
int gbm_bo_get_fd(void *b) { return -1; }
