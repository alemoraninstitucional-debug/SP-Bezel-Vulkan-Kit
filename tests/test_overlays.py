from pathlib import Path

from PIL import Image

from spkit.profiles import PROFILES, viewport
from tools.make_overlays import (
    CANVASES,
    CONSOLE_BRANDING,
    CONSOLE_THEMES,
    HANDHELD_SPECS,
    PICKLES_576,
    STYLES,
    main,
    pickles_viewport,
    render,
)


def _distinct_style_profiles():
    by_style = {}
    for prof in PROFILES.values():
        by_style.setdefault(prof.style, prof)
    return by_style


def test_render_required_styles_both_canvases():
    for style in ("snes", "gb", "psp"):
        prof = PROFILES[style]
        for canvas_name, (w, h) in CANVASES.items():
            vp = viewport(prof, w, h)
            vx, vy, vw, vh = vp
            img = render(style, (w, h), vp)

            assert isinstance(img, Image.Image)
            assert img.mode == "RGBA"
            assert img.size == (w, h)

            # Viewport center and inset corners must be fully transparent.
            cx, cy = vx + vw // 2, vy + vh // 2
            assert img.getpixel((cx, cy))[3] == 0
            assert img.getpixel((vx + 1, vy + 1))[3] == 0
            assert img.getpixel((vx + vw - 2, vy + 1))[3] == 0
            assert img.getpixel((vx + 1, vy + vh - 2))[3] == 0
            assert img.getpixel((vx + vw - 2, vy + vh - 2))[3] == 0

            # Entire viewport box must be completely transparent.
            vp_alpha = img.crop((vx, vy, vx + vw, vy + vh)).getchannel("A")
            assert vp_alpha.getextrema() == (0, 0)

            if vx > 0:
                assert img.getpixel((2, h // 2))[3] == 255
                assert img.getpixel((w - 3, h // 2))[3] == 255

            if style == "psp" and canvas_name == "lcd":
                assert img.getpixel((w // 2, h - 5))[3] == 255
            elif vx == 0 and vy == 0 and vw == w and vh == h:
                assert img.getchannel("A").getextrema() == (0, 0)


def test_render_full_canvas_and_letterboxed_styles():
    # Full canvas on LCD -> completely transparent PNG.
    for style in ("gba", "pokemini"):
        vp_lcd = viewport(PROFILES[style], *CANVASES["lcd"])
        assert vp_lcd == (0, 0, 720, 480)
        img_lcd = render(style, CANVASES["lcd"], vp_lcd)
        assert img_lcd.size == CANVASES["lcd"]
        assert img_lcd.getchannel("A").getextrema() == (0, 0)

        # On HDMI they have side panels.
        vp_hdmi = viewport(PROFILES[style], *CANVASES["hdmi"])
        assert vp_hdmi[0] > 0
        img_hdmi = render(style, CANVASES["hdmi"], vp_hdmi)
        assert img_hdmi.getpixel((2, 360))[3] == 255
        assert img_hdmi.getpixel((1277, 360))[3] == 255
        vx, vy, vw, vh = vp_hdmi
        assert img_hdmi.crop((vx, vy, vx + vw, vy + vh)).getchannel("A").getextrema() == (0, 0)

    # Letterboxed styles on LCD (y > 0) -> shell drawn above and below.
    w, h = CANVASES["lcd"]
    for style in ("vb", "ws", "wsc", "lynx"):
        vp = viewport(PROFILES[style], w, h)
        vx, vy, vw, vh = vp
        assert vy > 0
        assert vx == 0 and vw == w

        img = render(style, (w, h), vp)
        assert img.size == (w, h)
        assert img.crop((vx, vy, vx + vw, vy + vh)).getchannel("A").getextrema() == (0, 0)
        assert img.getpixel((w // 2, 1))[3] == 255
        assert img.getpixel((w // 2, h - 2))[3] == 255
        assert img.getpixel((20, 1))[3] == 255
        assert img.getpixel((w - 21, h - 2))[3] == 255


def test_all_distinct_styles_defined_and_valid():
    by_style = _distinct_style_profiles()
    assert set(by_style.keys()).issubset(set(STYLES.keys()))

    for style, prof in by_style.items():
        for w, h in CANVASES.values():
            vp = viewport(prof, w, h)
            vx, vy, vw, vh = vp
            img = render(style, (w, h), vp)
            assert img.mode == "RGBA"
            assert img.size == (w, h)
            assert img.crop((vx, vy, vx + vw, vy + vh)).getchannel("A").getextrema() == (0, 0)

            full_canvas = vx == 0 and vy == 0 and vw == w and vh == h
            if full_canvas:
                assert img.getchannel("A").getextrema() == (0, 0)
            elif vx > 0:
                assert img.getpixel((2, h // 2))[3] == 255
                assert img.getpixel((w - 3, h // 2))[3] == 255
            elif vy > 0:
                assert img.getpixel((w // 2, 1))[3] == 255
                assert img.getpixel((w // 2, h - 2))[3] == 255
            elif vy + vh < h:
                assert img.getpixel((w // 2, h - 2))[3] == 255


def test_styles_are_visually_distinct():
    w, h = CANVASES["hdmi"]
    samples = {}
    for style in ("gb", "snes", "nes", "md", "psx", "arcade", "a2600", "c64"):
        vp = viewport(PROFILES[style], w, h)
        img = render(style, (w, h), vp)
        samples[style] = img.tobytes()
    assert len(set(samples.values())) == len(samples)


def test_main_writes_overlays_cfgs_and_previews(tmp_path: Path):
    main(tmp_path)

    by_style = _distinct_style_profiles()
    spkit_dir = tmp_path / "overlays" / "SPKit"

    for style in by_style:
        style_dir = spkit_dir / style
        for canvas_name, expected_size in CANVASES.items():
            png_path = style_dir / f"{canvas_name}.png"
            cfg_path = style_dir / f"{canvas_name}.cfg"
            assert png_path.is_file(), f"Missing {png_path}"
            assert cfg_path.is_file(), f"Missing {cfg_path}"

            cfg_raw = cfg_path.read_bytes()
            assert b"\r\n" not in cfg_raw
            cfg_text = cfg_raw.decode("utf-8")
            assert "overlay0_full_screen = true" in cfg_text
            assert f"overlay0_overlay = {canvas_name}.png" in cfg_text

            if style in ("snes", "gb", "psp", "gba", "vb", "vertical"):
                with Image.open(png_path) as im:
                    assert im.size == expected_size
                    assert im.mode == "RGBA"

    for preview_name in ("all_lcd.png", "all_hdmi.png"):
        preview_path = tmp_path / "preview" / preview_name
        assert preview_path.is_file(), f"Missing {preview_path}"
        with Image.open(preview_path) as im:
            assert im.width > 400 and im.height > 200


def test_handheld_screen_surrounds_lens_and_shell():
    expected_handhelds = {
        "gb", "gbc", "gba", "gg", "ngp", "ngpc",
        "ws", "wsc", "lynx", "pokemini", "psp", "vb",
    }
    assert expected_handhelds.issubset(set(HANDHELD_SPECS.keys()))

    # GB: near-black realistic bezel with soft outer-edge vignette (no flat grey slab/rim)
    # and a red LED whose Gaussian bloom diffuses warmly into the surrounding bezel.
    for canvas_name, (w, h) in CANVASES.items():
        vp = viewport(PROFILES["gb"], w, h)
        vx, vy, vw, vh = vp
        img = render("gb", (w, h), vp)
        inner_top_px = img.getpixel((vx - 25, h // 6))
        edge_top_px = img.getpixel((3, h // 6))
        assert inner_top_px[3] == 255 and edge_top_px[3] == 255
        # Dark realistic lens near viewport and deep vignette at outer edge.
        assert max(inner_top_px[:3]) < 45
        assert max(edge_top_px[:3]) < 25
        assert sum(edge_top_px[:3]) <= sum(inner_top_px[:3]) + 6

        # Red LED core and wide surrounding red halo bleeding into the left bezel.
        led_x = int(round(vx * 0.49))
        led_y = int(round(h * 0.482))
        core_px = img.getpixel((led_x, led_y))
        halo_off = 14 if canvas_name == "lcd" else 28
        halo_px = img.getpixel((min(vx - 4, led_x + halo_off), led_y))
        assert core_px[0] > 215 and core_px[1] > 140
        assert halo_px[0] > halo_px[2] + 30

    # GBC: matte-satin dark charcoal bezel with outer-edge vignette (no bright shell slab).
    for w, h in CANVASES.values():
        vp = viewport(PROFILES["gbc"], w, h)
        vx, vy, vw, vh = vp
        img = render("gbc", (w, h), vp)
        lens_px = img.getpixel((vx - 25, h // 6))
        edge_px = img.getpixel((3, h // 6))
        assert lens_px[3] == 255 and edge_px[3] == 255
        assert max(lens_px[:3]) < 55
        assert max(edge_px[:3]) < 30

    # GBA, PokeMini, WS, WSC, NGP, NGPC, GG, Lynx on HDMI: realistic dark bezel + outer vignette + colored LED glow.
    w, h = CANVASES["hdmi"]
    for style in ("gba", "pokemini", "ws", "wsc", "ngp", "ngpc", "gg", "lynx"):
        vp = viewport(PROFILES[style], w, h)
        vx, vy, vw, vh = vp
        img = render(style, (w, h), vp)
        lens_px = img.getpixel((vx - 20, h // 6))
        edge_px = img.getpixel((4, h // 6))
        assert lens_px[3] == 255 and edge_px[3] == 255
        assert max(lens_px[:3]) < 55
        assert max(edge_px[:3]) < 30
        led_zone = _opaque_rgb_colors(img.crop((4, int(h * 0.25), vx - 4, int(h * 0.55))))
        if style in ("gba", "pokemini", "ws", "wsc"):
            assert any(g > 150 and g > r + 40 for r, g, b in led_zone)
        elif style == "lynx":
            assert any(r > 180 and g > 100 and b < 90 for r, g, b in led_zone)
        else:
            assert any(r > 160 and r > b + 60 for r, g, b in led_zone)

    # PSP: glossy piano-black front bar with brighter chrome bottom edge on LCD, transparent on HDMI.
    vp_psp_lcd = viewport(PROFILES["psp"], *CANVASES["lcd"])
    psp_lcd = render("psp", CANVASES["lcd"], vp_psp_lcd)
    face_px = psp_lcd.getpixel((360, 425))
    chrome_px = psp_lcd.getpixel((360, 476))
    assert face_px[3] == 255 and chrome_px[3] == 255
    assert max(face_px[:3]) < 65
    assert sum(chrome_px[:3]) > sum(face_px[:3]) + 180

    vp_psp_hdmi = viewport(PROFILES["psp"], *CANVASES["hdmi"])
    psp_hdmi = render("psp", CANVASES["hdmi"], vp_psp_hdmi)
    assert psp_hdmi.getchannel("A").getextrema() == (0, 0)

    # All 12 handhelds produce mutually distinct HDMI overlays.
    hdmi_bytes = {}
    for style in sorted(expected_handhelds):
        vp = viewport(PROFILES[style], *CANVASES["hdmi"])
        hdmi_bytes[style] = render(style, CANVASES["hdmi"], vp).tobytes()
    assert len(set(hdmi_bytes.values())) == len(expected_handhelds)


def test_redesigned_console_bezels_lcd_opaque_colors_and_distinct():
    by_style = _distinct_style_profiles()
    redesigned = {
        style: prof
        for style, prof in by_style.items()
        if style not in HANDHELD_SPECS
    }
    assert len(redesigned) >= 39
    assert set(redesigned.keys()).issubset(set(CONSOLE_THEMES.keys()))

    w_lcd, h_lcd = CANVASES["lcd"]
    lcd_bytes = {}
    for style, prof in sorted(redesigned.items()):
        vp = viewport(prof, w_lcd, h_lcd)
        vx, vy, vw, vh = vp
        img = render(style, (w_lcd, h_lcd), vp)

        # Viewport completely transparent; left & right bands completely opaque.
        assert img.crop((vx, vy, vx + vw, vy + vh)).getchannel("A").getextrema() == (0, 0)
        assert img.crop((0, 0, vx, h_lcd)).getchannel("A").getextrema() == (255, 255)
        assert img.crop((vx + vw, 0, w_lcd, h_lcd)).getchannel("A").getextrema() == (255, 255)

        # Every redesigned style's LCD image has at least 3 distinct opaque colors.
        colors = img.getcolors(maxcolors=w_lcd * h_lcd)
        assert colors is not None
        opaque_rgb = {rgba[:3] for _, rgba in colors if rgba[3] == 255}
        assert len(opaque_rgb) >= 3, f"{style} LCD has too few opaque colors: {len(opaque_rgb)}"
        lcd_bytes[style] = img.tobytes()

    # All redesigned non-handheld styles produce mutually distinct LCD overlays.
    assert len(set(lcd_bytes.values())) == len(redesigned)

    # All redesigned non-handheld styles also produce mutually distinct HDMI overlays.
    w_hdmi, h_hdmi = CANVASES["hdmi"]
    hdmi_bytes = {}
    for style, prof in sorted(redesigned.items()):
        vp = viewport(prof, w_hdmi, h_hdmi)
        vx, vy, vw, vh = vp
        img = render(style, (w_hdmi, h_hdmi), vp)
        assert img.crop((vx, vy, vx + vw, vy + vh)).getchannel("A").getextrema() == (0, 0)
        assert img.crop((0, 0, vx, h_hdmi)).getchannel("A").getextrema() == (255, 255)
        assert img.crop((vx + vw, 0, w_hdmi, h_hdmi)).getchannel("A").getextrema() == (255, 255)
        hdmi_bytes[style] = img.tobytes()

    assert len(set(hdmi_bytes.values())) == len(redesigned)


def _opaque_rgb_colors(img: Image.Image):
    colors = img.getcolors(maxcolors=img.width * img.height)
    assert colors is not None
    return [rgba[:3] for _, rgba in colors if rgba[3] == 255]


def test_handheld_frames_wordmarks_and_psp_bar():
    # Every non-handheld console theme has branding metadata for vertical names/emblems.
    assert set(CONSOLE_THEMES.keys()).issubset(set(CONSOLE_BRANDING.keys()))

    # GB HDMI: wide lens fills band (no D-pad or buttons where controls previously lived);
    # upper-right band has vertical navy & magenta lines and mid-right has bright GAME BOY lettering.
    w_hdmi, h_hdmi = CANVASES["hdmi"]
    vp_gb_h = viewport(PROFILES["gb"], w_hdmi, h_hdmi)
    gb_hdmi = render("gb", (w_hdmi, h_hdmi), vp_gb_h)
    vx, vy, vw, vh = vp_gb_h
    # Former D-pad area at (60, 432) is now clean near-black warm-dark bezel (no D-pad or bright flat slab).
    former_dpad_px = gb_hdmi.getpixel((60, 432))
    assert former_dpad_px[3] == 255
    assert max(former_dpad_px[:3]) < 55

    # Upper-right GB band contains both navy (B > R + 40) and magenta (R > G + 60, B > G + 25) line pixels.
    upper_right = gb_hdmi.crop((vx + vw + 10, 40, w_hdmi - 25, int(h_hdmi * 0.30)))
    ur_colors = _opaque_rgb_colors(upper_right)
    assert any(r < 110 and b > r + 40 for r, g, b in ur_colors)
    assert any(r > g + 60 and b > g + 25 for r, g, b in ur_colors)

    # Mid-right GB band contains bright white/light-grey "GAME BOY" pixels.
    mid_right = gb_hdmi.crop((vx + vw + 10, int(h_hdmi * 0.36), w_hdmi - 25, int(h_hdmi * 0.68)))
    assert any(r > 200 and g > 200 and b > 200 for r, g, b in _opaque_rgb_colors(mid_right))

    # GBC LCD: right band contains vibrant multicolor COLOR letters (red, green, yellow, blue).
    w_lcd, h_lcd = CANVASES["lcd"]
    vp_gbc = viewport(PROFILES["gbc"], w_lcd, h_lcd)
    gbc_lcd = render("gbc", (w_lcd, h_lcd), vp_gbc)
    gvx, gvy, gvw, gvh = vp_gbc
    gbc_right = _opaque_rgb_colors(gbc_lcd.crop((gvx + gvw + 4, 40, w_lcd - 12, h_lcd - 40)))
    assert any(r > 180 and g < 90 for r, g, b in gbc_right)
    assert any(g > 140 and r < 110 for r, g, b in gbc_right)
    assert any(r > 190 and g > 160 and b < 90 for r, g, b in gbc_right)
    assert any(b > 160 and r < 90 for r, g, b in gbc_right)

    # PSP LCD: bottom bar has bright chrome-white glyphs/wordmark across all button zones.
    vp_psp = viewport(PROFILES["psp"], w_lcd, h_lcd)
    psp_lcd = render("psp", (w_lcd, h_lcd), vp_psp)
    for x0, x1 in ((15, 65), (95, 205), (270, 445), (465, 555), (565, 710)):
        zone = psp_lcd.crop((x0, 434, x1, 470))
        assert any(r > 185 and g > 190 and b > 200 for r, g, b in _opaque_rgb_colors(zone))


def test_all_styles_render_pickles_576():
    _name, (w, h) = PICKLES_576
    assert (w, h) == (720, 576)
    for style, prof in _distinct_style_profiles().items():
        vp = pickles_viewport(prof, w, h)
        vx, vy, vw, vh = vp
        img = render(style, (w, h), vp)
        assert img.mode == "RGBA"
        assert img.size == (w, h)
        assert img.crop((vx, vy, vx + vw, vy + vh)).getchannel("A").getextrema() == (0, 0)

        outside_max = 0
        for box in (
            (0, 0, vx, h),
            (vx + vw, 0, w, h),
            (0, 0, w, vy),
            (0, vy + vh, w, h),
        ):
            if box[2] > box[0] and box[3] > box[1]:
                outside_max = max(
                    outside_max, img.crop(box).getchannel("A").getextrema()[1]
                )
        assert outside_max > 0, f"{style} at 720x576 is fully transparent outside viewport"
