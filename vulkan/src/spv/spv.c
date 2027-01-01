#include <dlfcn.h>
#include <stdio.h>
#include <string.h>
#include "shaders.h"
int main(void){ void*h=dlopen("/tmp/k/libshaderc_shared.so",RTLD_NOW); if(!h){puts(dlerror());return 1;}
#define S(r,n,p) r(*n)p=(r(*)p)dlsym(h,"shaderc_" #n); if(!n){puts(#n);return 1;}
S(void*,compiler_initialize,(void)) S(void*,compile_options_initialize,(void)) S(void,compile_options_set_optimization_level,(void*,int)) S(void*,compile_into_spv,(void*,const char*,size_t,int,const char*,const char*,void*)) S(int,result_get_compilation_status,(void*)) S(const char*,result_get_error_message,(void*)) S(size_t,result_get_length,(void*)) S(const char*,result_get_bytes,(void*))
void*c=compiler_initialize(),*o=compile_options_initialize(); compile_options_set_optimization_level(o,2);
struct{const char*n,*s;int k;}t[]={{"vert",src_vert,0},{"easu",src_easu,1},{"rcas",src_rcas,1},{"copy",src_copy,1}};
for(int i=0;i<4;i++){void*r=compile_into_spv(c,t[i].s,strlen(t[i].s),t[i].k,t[i].n,"main",o); if(result_get_compilation_status(r)){fprintf(stderr,"%s\n",result_get_error_message(r));return 1;}
const unsigned*w=(void*)result_get_bytes(r); size_t n=result_get_length(r)/4; printf("static const uint32_t spv_%s[] = {",t[i].n); for(size_t j=0;j<n;j++)printf("%s0x%x,",j%12?"":"\n\t",w[j]); printf("\n};\n"); fprintf(stderr,"%s %zu\n",t[i].n,n);} return 0;}
