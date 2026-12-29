import pytest

from qsys_mock import Plugin


@pytest.fixture
def plugin():
    return Plugin()


OFF = (0x08, 0x0A, 0x14)


def brightness(color):
    return sum(color)


def rgb(hex_color):
    return tuple(int(hex_color[i:i + 2], 16) for i in (1, 3, 5))


def set_level(controls, ch, db):
    controls[f"level_{ch}"].Value = db


# ---------------------------------------------------------------- design time

@pytest.mark.parametrize("channels", [1, 8, 64])
@pytest.mark.parametrize("shape", ["Round", "Square"])
@pytest.mark.parametrize("source", ["Individual Channels", "Meter Component"])
def test_every_layout_key_is_a_control(plugin, channels, shape, source):
    for page in (1, 2):
        props = plugin.props(page_index=page, Channels=channels, LED_Shape=shape,
                             Level_Source=source)
        names = {c.Name for c in plugin.controls(props)}
        layout, _ = plugin.layout(props)
        assert set(layout) <= names


@pytest.mark.parametrize("size", [12, 36, 128])
def test_leds_and_names_do_not_overlap(plugin, size):
    props = plugin.props(Channels=4, LED_Size=size)
    layout, _ = plugin.layout(props)
    rects = [(v.Position[1], v.Position[2], v.Size[1], v.Size[2]) for v in layout.values()]
    for i, a in enumerate(rects):
        for b in rects[i + 1:]:
            overlap = (a[0] < b[0] + b[2] and b[0] < a[0] + a[2]
                       and a[1] < b[1] + b[3] and b[1] < a[1] + a[3])
            assert not overlap, (a, b)


def test_round_led_is_a_circle(plugin):
    layout, _ = plugin.layout(plugin.props(Channels=1, LED_Size=36))
    assert layout["led_1"].CornerRadius == 18


# ------------------------------------------------------------------- runtime

def test_silence_turns_led_off(plugin):
    c = plugin.boot(Channels=1)
    set_level(c, 1, -100)
    plugin.tick()
    assert c.led_1.Boolean is True     # always lit; the color shows silence
    assert rgb(c.led_1.Color) == OFF


def test_fade_in_gets_brighter_below_blue(plugin):
    # Regression: below the blue point the LED went straight to a flat color.
    # Between Fade In From (-80) and Full Blue At (-48) it should brighten.
    c = plugin.boot(Channels=1)
    seen = []
    for db in (-80, -72, -64, -56, -48):
        set_level(c, 1, db)
        plugin.tick()
        seen.append(rgb(c.led_1.Color))
    assert seen[0] == OFF
    levels = [brightness(x) for x in seen]
    assert levels == sorted(levels) and len(set(levels)) == len(levels)
    assert all(b >= r for r, g, b in seen)     # stays in the blue family


def test_low_level_is_blue_and_top_is_red(plugin):
    c = plugin.boot(Channels=2)
    set_level(c, 1, -47)   # just above the default -48 full-blue point
    set_level(c, 2, 6)     # past the 0 dB top of the range
    plugin.tick()
    r, g, b = rgb(c.led_1.Color)
    assert c.led_1.Boolean and b > 200 and r < 20
    assert c.led_2.Boolean and rgb(c.led_2.Color) == (255, 0, 0)


def test_color_moves_through_the_gradient(plugin):
    c = plugin.boot(Channels=1)
    reds = []
    for db in (-40, -24, -12, -6, -2, 0):
        set_level(c, 1, db)
        plugin.tick()
        reds.append(rgb(c.led_1.Color)[0])
    assert reds == sorted(reds) and reds[0] < reds[-1]


def test_release_fades_color_back_down(plugin):
    c = plugin.boot(Channels=1)
    set_level(c, 1, 0)
    plugin.tick()
    set_level(c, 1, -100)
    plugin.tick()           # 20 dB/s * 0.05 s = 1 dB fall -> still nearly red
    r1 = rgb(c.led_1.Color)[0]
    assert c.led_1.Boolean and r1 > 200
    plugin.tick(20)         # ~21 dB down after a second
    assert rgb(c.led_1.Color)[0] < r1
    plugin.tick(60)         # long gone
    assert rgb(c.led_1.Color) == OFF


def test_range_properties_rescale_colors(plugin):
    c = plugin.boot(Channels=1, overrides={
        "Fade In From (dB)": -30, "Full Blue At (dB)": -20, "Full Red At (dB)": -10})
    set_level(c, 1, -30)
    plugin.tick()
    assert rgb(c.led_1.Color) == OFF
    set_level(c, 1, -10)
    plugin.tick()
    assert rgb(c.led_1.Color) == (255, 0, 0)


def test_mid_level_is_not_red_with_default_properties(plugin):
    # Regression: in Designer the LED stayed red because the range and release
    # knobs started at their Min values instead of their intended defaults.
    c = plugin.boot(Channels=1)
    set_level(c, 1, -30)
    plugin.tick()
    r, g, b = rgb(c.led_1.Color)
    assert b > r


def test_color_recovers_quickly_after_a_peak(plugin):
    c = plugin.boot(Channels=1)
    set_level(c, 1, 20)
    plugin.tick()
    set_level(c, 1, -30)
    plugin.tick(60)         # 3 s at 20 dB/s is 60 dB, back down to -30
    r, g, b = rgb(c.led_1.Color)
    assert b > r


def test_release_property_sets_fall_rate(plugin):
    c = plugin.boot(Channels=1, overrides={"Release (dB/s)": 200})
    set_level(c, 1, 0)
    plugin.tick()
    set_level(c, 1, -100)
    plugin.tick(8)          # 200 dB/s * 0.4 s = 80 dB, down to the -80 fade floor
    assert rgb(c.led_1.Color) == OFF


def test_named_component_source(plugin):
    c = plugin.boot(Channels=1, components={"Mic1": {"meter.1": 0}})
    c.comp_1.String = "Mic1"
    c.ctrl_1.String = "meter.1"
    c.comp_1.EventHandler(c.comp_1)
    set_level(c, 1, -100)   # pin is ignored once a component is bound
    plugin.tick()
    assert rgb(c.led_1.Color) == (255, 0, 0)
    assert c.Status.Value == 0


def test_missing_component_reports_fault(plugin):
    c = plugin.boot(Channels=2)
    c.comp_2.String = "Nope"
    c.ctrl_2.String = "meter.1"
    c.ctrl_2.EventHandler(c.ctrl_2)
    assert c.Status.Value == 2
    assert "Ch 2" in c.Status.String
    plugin.tick()  # falls back to the pin, must not error


def test_color_sweep_ignores_input(plugin):
    c = plugin.boot(Channels=2, overrides={"Diagnostics": "Color Sweep"})
    set_level(c, 1, -100)
    seen = set()
    for _ in range(100):
        plugin.tick()
        seen.add(c.led_2.Color)
    assert len(seen) > 50
    assert "#FF0000" in seen and "#080A14" in seen


def test_log_mode_runs(plugin):
    c = plugin.boot(Channels=2, overrides={"Diagnostics": "Log"})
    set_level(c, 1, -10)
    plugin.tick(40)
    assert rgb(c.led_1.Color) != OFF


def test_runtime_error_is_reported_not_fatal(plugin):
    c = plugin.boot(Channels=1)
    plugin.lua.execute("Controls.level_1.Value = nil")
    plugin.tick()
    assert c.Status.Value == 2 and "Script error" in c.Status.String


def test_timer_survives_garbage_collection(plugin):
    # Regression: the meter timer was a local, so Q-SYS garbage collected it a
    # few seconds after start and the LEDs froze (sweep ran once, then stopped).
    c = plugin.boot(Channels=1)
    plugin.tick()
    set_level(c, 1, -30)
    plugin.tick(100)
    r, g, b = rgb(c.led_1.Color)
    assert b > r


def test_peak_hold_is_off_by_default(plugin):
    c = plugin.boot(Channels=1)
    set_level(c, 1, 0)
    plugin.tick()
    set_level(c, 1, -100)
    plugin.tick()           # release starts on the very next update
    assert rgb(c.led_1.Color) != (255, 0, 0)


def test_peak_hold_keeps_peak_color_then_releases(plugin):
    c = plugin.boot(Channels=1, overrides={"Peak Hold (s)": 1.0})
    set_level(c, 1, 0)
    plugin.tick()
    set_level(c, 1, -100)
    plugin.tick(20)         # 1 s of hold at 20 updates/s
    assert rgb(c.led_1.Color) == (255, 0, 0)
    plugin.tick()           # hold over, release begins
    assert rgb(c.led_1.Color) != (255, 0, 0)
    plugin.tick(100)
    assert rgb(c.led_1.Color) == OFF


def test_new_peak_restarts_hold(plugin):
    c = plugin.boot(Channels=1, overrides={"Peak Hold (s)": 0.5})
    set_level(c, 1, -10)
    plugin.tick()
    held = c.led_1.Color
    set_level(c, 1, -100)
    plugin.tick(8)
    set_level(c, 1, -10)    # same level again before the hold runs out
    plugin.tick()
    set_level(c, 1, -100)
    plugin.tick(10)         # a full hold from the second peak
    assert c.led_1.Color == held
    plugin.tick()
    assert c.led_1.Color != held


# ----------------------------------------------------------- whole-meter source

METER = {"Level Source": "Meter Component"}


def meter(*levels):
    ctrls = {f"meter.{i}": db for i, db in enumerate(levels, 1)}
    ctrls.update({f"peak.{i}": 0 for i in range(1, len(levels) + 1)})
    return ctrls


def test_meter_mode_has_no_per_channel_inputs(plugin):
    names = {c.Name for c in plugin.controls(plugin.props(Channels=4, overrides=METER))}
    assert "meter" in names
    assert not any(n.startswith(("level_", "comp_", "ctrl_")) for n in names)


def test_meter_list_only_offers_same_channel_count(plugin):
    c = plugin.boot(Channels=2, overrides=METER, types={"NotAMeter": "gain"}, components={
        "Stereo B": meter(0, 0), "Stereo A": meter(0, 0), "Mono": meter(0),
        "NotAMeter": meter(0, 0)})
    assert list(c.meter.Choices.values()) == ["Stereo A", "Stereo B"]
    assert "Select a meter" in c.Status.String
    plugin.tick()
    assert rgb(c.led_1.Color) == OFF


def test_selecting_a_meter_maps_every_channel(plugin):
    c = plugin.boot(Channels=3, overrides=METER, components={"Mics": meter(-100, -48, 0)})
    c.meter.String = "Mics"
    c.meter.EventHandler(c.meter)
    plugin.tick()
    assert c.Status.Value == 0
    assert [rgb(c[f"led_{i}"].Color) for i in (1, 2, 3)] == [OFF, (0, 0x30, 255), (255, 0, 0)]


def test_saved_meter_binds_at_start(plugin):
    c = plugin.boot(Channels=1, overrides=METER, components={"Mics": meter(0)}, saved={"meter": "Mics"})
    plugin.tick()
    assert c.Status.Value == 0 and rgb(c.led_1.Color) == (255, 0, 0)


@pytest.mark.parametrize("name, message", [("Gone", "Can't find"), ("Mics", "has 1 channels")])
def test_unusable_meter_reports_fault_and_stays_dark(plugin, name, message):
    c = plugin.boot(Channels=2, overrides=METER, components={"Mics": meter(0)}, saved={"meter": name})
    plugin.tick()
    assert c.Status.Value == 2 and message in c.Status.String
    assert rgb(c.led_1.Color) == OFF


# --------------------------------------------------------------- stereo pairs

@pytest.mark.parametrize("text, expected, bad", [
    ("", {}, False),
    ("All", {1: 2, 3: 4}, False),            # channel 5 is left over, stays mono
    ("1-2, 4-5", {1: 2, 4: 5}, False),
    ("2 - 3;", {2: 3}, False),
    ("1-3, 4-5", {4: 5}, True),              # not side by side
    ("1-2, 2-3", {1: 2}, True),              # channel used twice
    ("5-6, 0-1, x", {}, True),               # out of range, nonsense
])
def test_parse_pairs(plugin, text, expected, bad):
    result = plugin.g.ParsePairs(text, 5)
    pairs, err = result if isinstance(result, tuple) else (result, None)
    assert dict(pairs.items()) == expected
    assert bool(err) == bad


@pytest.mark.parametrize("source", ["Individual Channels", "Meter Component"])
def test_stereo_layout_keys_are_controls(plugin, source):
    for page in (1, 2):
        props = plugin.props(page_index=page, Channels=5, Stereo_Pairs="All", Level_Source=source)
        layout, _ = plugin.layout(props)
        assert set(layout) <= {c.Name for c in plugin.controls(props)}


def test_pair_has_one_led_and_closes_the_gap(plugin):
    props = plugin.props(Channels=4, Stereo_Pairs="1-2")
    layout, _ = plugin.layout(props)
    assert set(layout) == {"led_1", "name_1", "led_3", "name_3", "led_4", "name_4"}
    mono, _ = plugin.layout(plugin.props(Channels=3))
    assert layout["led_4"].Position[1] == mono["led_3"].Position[1]
    # Both sides still have their own input
    assert {"level_1", "level_2"} <= {c.Name for c in plugin.controls(props)}


@pytest.mark.parametrize("a, b, expected", [
    (-20, -20, -20), (0, -100, -3.01), (-100, 0, -3.01), (-10, -20, -12.6), (-100, -100, -100)])
def test_stereo_level_is_power_average(plugin, a, b, expected):
    assert plugin.g.StereoLevel(a, b) == pytest.approx(expected, abs=0.01)


def test_matched_pair_looks_like_mono(plugin):
    c = plugin.boot(Channels=3, Stereo_Pairs="1-2")
    for db in (-30, -6, 0, -100):
        for i in (1, 2, 3):
            set_level(c, i, db)
        plugin.tick(5)
        assert c.led_1.Color == c.led_3.Color
    plugin.tick(200)
    assert rgb(c.led_1.Color) == OFF


def test_peak_hold_applies_to_combined_level(plugin):
    c = plugin.boot(Channels=2, Stereo_Pairs="1-2", overrides={"Peak Hold (s)": 1.0})
    set_level(c, 2, 0)      # peak on the right side only
    plugin.tick()
    held = c.led_1.Color
    set_level(c, 2, -100)
    plugin.tick(20)
    assert c.led_1.Color == held
    plugin.tick()
    assert c.led_1.Color != held


def test_bad_pair_reports_fault_and_stays_mono(plugin):
    c = plugin.boot(Channels=4, Stereo_Pairs="1-3")
    set_level(c, 3, 0)
    plugin.tick()
    assert c.Status.Value == 2 and "1-3" in c.Status.String
    assert rgb(c.led_3.Color) == (255, 0, 0)


@pytest.mark.parametrize("diag", ["Log", "Color Sweep"])
def test_diagnostics_run_with_stereo(plugin, diag):
    c = plugin.boot(Channels=3, Stereo_Pairs="1-2", overrides={"Diagnostics": diag})
    plugin.tick(40)
    assert c.Status.Value == 0


def test_stereo_with_meter_component(plugin):
    c = plugin.boot(Channels=2, overrides=METER, Stereo_Pairs="All",
                    components={"Mics": meter(0, 0)}, saved={"meter": "Mics"})
    plugin.tick()
    assert c.Status.Value == 0
    assert rgb(c.led_1.Color) == (255, 0, 0)
