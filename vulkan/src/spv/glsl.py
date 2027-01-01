"""Makes shaders.h, the GLSL that spv.c compiles (with libshaderc_shared.so) into ../vkpost_spv.h. Run from vulkan/"""
import re
def body(f):
    s=open(f,encoding='utf-8').read(); return s
a=body('shaders/fsr/shaders/fsr-pass0.glsl'); a=a[a.index('vec3 FsrEasuCF('):a.index('void main()',a.index('vec3 FsrEasuCF('))].replace('COMPAT_TEXTURE(Source,p)','textureLod(Source,p,0.0)')
b=body('shaders/fsr/shaders/fsr-pass1.glsl'); b=b[b.index('#define FSR_RCAS_LIMIT'):b.rindex('vec4 FsrRcasLoadF(vec2 p) {')].replace('vec4 FsrRcasLoadF(vec2 p);','ivec2 last;\nvec4 FsrRcasLoadF(vec2 p) { return texelFetch(Source,clamp(ivec2(p),ivec2(0),last),0); }')
h='#version 450\nprecision highp float;\nlayout(set=0,binding=0) uniform sampler2D Source;\nlayout(push_constant) uniform P { vec4 rect; float turn; } pc;\nlayout(location=0) out vec4 FragColor;\n'
# turn: width of the upright screen when the panel is mounted on its side (RG28XX), 0 for the others
h+='vec2 at(){ vec2 p=gl_FragCoord.xy; return (pc.turn>0.0?vec2(pc.turn-p.y,p.x):p)-pc.rect.xy; }\n'

o={'vert':'#version 450\nvoid main(){ vec2 p=vec2(gl_VertexIndex==1?3.0:-1.0,gl_VertexIndex==2?3.0:-1.0); gl_Position=vec4(p,0.0,1.0); }\n',
'easu':h+a+'''void main(){ vec3 c; vec4 a0,a1,a2,a3; vec2 s=vec2(textureSize(Source,0));
 FsrEasuCon(a0,a1,a2,a3,s,s,pc.rect.zw); FsrEasuF(c,floor(at()),a0,a1,a2,a3); FragColor=vec4(c,1.0); }\n''',
'rcas':h+b+'''void main(){ last=textureSize(Source,0)-1; FragColor=vec4(clamp(FsrRcasF(floor(at()),exp2(-0.2)),0.0,1.0),1.0); }\n''',
'copy':h+'void main(){ FragColor=textureLod(Source,at()/pc.rect.zw,0.0); }\n'}
import json
with open('src/spv/shaders.h','w',newline='\n') as f:
    for k,v in o.items(): f.write('static const char src_%s[]=%s;\n'%(k,'\n'.join(json.dumps(l+'\n') for l in v.splitlines())))
