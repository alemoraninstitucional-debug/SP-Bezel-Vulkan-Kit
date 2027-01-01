set -e; cd /b/pp; tr -d '\r' < /b/ed.py > ed2.py; [ -e patched ] || { python3 -I ed2.py; touch patched; }; (cd ppsspp; git diff > ../full.diff; git diff --stat)
mkdir -p dep/inc dep/lib dep/cm; cp -r sdl3/include/SDL3 dep/inc/; for d in EGL GLES2 GLES3 KHR; do cp -r sdl3/src/video/khronos/$d dep/inc/; done
mkdir -p dep/inc/SDL3_ttf; for h in SDL_ttf SDL_textengine; do [ -s dep/inc/SDL3_ttf/$h.h ] || curl -fsS -m 30 https://raw.githubusercontent.com/libsdl-org/SDL_ttf/release-3.2.2/include/SDL3_ttf/$h.h -o dep/inc/SDL3_ttf/$h.h; done
cp /b/jl/* dep/lib/; for l in SDL3 SDL3_ttf; do ln -sf lib$l.so.0 dep/lib/lib$l.so; done
A=/usr/lib/aarch64-linux-gnu; ln -sf $A/libGLESv2.so.2 dep/lib/libGLESv2.so; ln -sf $A/libEGL.so.1 dep/lib/libEGL.so
for l in SDL3 SDL3_ttf; do printf 'if(NOT TARGET %s::%s)\nadd_library(%s::%s SHARED IMPORTED)\nset_target_properties(%s::%s PROPERTIES IMPORTED_LOCATION /b/pp/dep/lib/lib%s.so.0 IMPORTED_SONAME lib%s.so.0 INTERFACE_INCLUDE_DIRECTORIES /b/pp/dep/inc)\nendif()\nset(%s_FOUND TRUE)\n' $l $l $l $l $l $l $l $l $l > dep/cm/${l}Config.cmake; done
cat > tc.cmake <<'T'
set(CMAKE_SYSTEM_NAME Linux)
set(CMAKE_SYSTEM_PROCESSOR aarch64)
set(CMAKE_C_COMPILER aarch64-linux-gnu-gcc)
set(CMAKE_CXX_COMPILER aarch64-linux-gnu-g++)
set(CMAKE_C_FLAGS_INIT "-mcpu=cortex-a53 -I/b/pp/dep/inc")
set(CMAKE_CXX_FLAGS_INIT "-mcpu=cortex-a53 -I/b/pp/dep/inc")
set(CMAKE_EXE_LINKER_FLAGS_INIT "-L/b/pp/dep/lib -static-libstdc++ -static-libgcc -Wl,--allow-shlib-undefined")
set(CMAKE_LIBRARY_PATH /b/pp/dep/lib)
set(SDL3_DIR /b/pp/dep/cm)
set(SDL3_ttf_DIR /b/pp/dep/cm)
set(ENV{PKG_CONFIG_LIBDIR} /nonexistent)
T
cmake -S ppsspp -B out -G Ninja -DCMAKE_TOOLCHAIN_FILE=/b/pp/tc.cmake -DCMAKE_BUILD_TYPE=Release -DUSING_X11_VULKAN=OFF -DUSE_WAYLAND_WSI=OFF -DARM64=ON -DUSING_GLES2=ON -DUSING_EGL=OFF -DPPSSPP_NO_X11=ON -DUSE_DISCORD=OFF -DHEADLESS=OFF -DUSE_SYSTEM_LIBPNG=OFF -DUSE_VULKAN_DISPLAY_KHR=ON > cmake.log 2>&1 || { tail -30 cmake.log; exit 1; }
tail -4 cmake.log; grep -iE "ffmpeg|vulkan|font|warning" cmake.log | head
