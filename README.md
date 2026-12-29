# qsys-gradientmeter: Gradient LED Meter (Q-SYS plugin)

One LED per channel whose color follows the audio level: dark when there is no
signal, fading up to blue, through green and yellow, to red at the top of the range.
It's inspired by the signal LEDs on an Allen & Heath SQ console and built for
Q-SYS Designer 10.x.

![preview](docs/preview.png)

## Install

1. Copy `Gradient LED Meter.qplug` to `Documents\QSC\Q-Sys Designer\Plugins\`.
2. Restart Designer. The plugin is under **Schematic Library → Plugins → Meters**.
3. Drag it into the schematic and set its properties:

| Property | Options |
|---|---|
| Channels | 1–64 LEDs |
| Level Source | Individual Channels (default), or Meter Component to read a whole Q-SYS meter by script |
| Stereo Pairs | Default empty (all mono). Side-by-side channels to draw as one pill, like `1-2, 7-8`, or `All` |
| Color Scheme | Blue to Red, Blue to Red (no green), Green to Red (Classic) |
| LED Shape | Round or Square |
| LED Size | 12–128 px |
| Fade In From (dB) | Default −80. At and below this the LED is near-black (silence) |
| Full Blue At (dB) | Default −48. Between Fade In From and here the LED brightens from dark to deep blue |
| Full Red At (dB) | Default 0. At and above this the LED is solid red |
| Release (dB/s) | Default 20. How fast the color falls back after a peak (rise is instant) |
| Peak Hold (s) | Default 0 (off). Holds the peak color this long before the release starts |
| Diagnostics | Off, Log (prints each channel's level and color once a second), or Color Sweep (cycles every LED through the gradient, ignoring the input) |

## Feeding it audio levels

### From a whole meter (no wiring)

1. Give the Q-SYS **Meter** component a **Code Name** and set its **Script Access**
   to `Script` or `All`.
2. On the plugin, set **Channels** to the meter's channel count and **Level Source**
   to `Meter Component`.
3. Run or emulate the design and pick the meter from the list on the **Setup** page.

Channel 1 follows meter channel 1, and so on. The list only shows meters with the
same channel count. If the selected meter is missing or its count no longer
matches, the LEDs go dark and **Status** says why. The LEDs show whatever the
meter shows, so its Peak/RMS setting applies here too. Switching to this mode
removes the plugin's Level In pins.

### Channel by channel

With **Level Source** set to `Individual Channels`, each channel can take its
level in either of two ways.

**A. Wire a pin (simplest).** On any meter (Meter, Gain, Mixer, etc.), enable
the meter's output control pin and wire it to the plugin's **Level In** pin
for that channel.

**B. Point it at a named component.** On the plugin's **Setup** page, enter
the component's **Code Name** and the control name (for example `meter.1`).
The source component must have **Script Access** set to `Script` or `All`.
A channel with a component set ignores its pin. If a name can't be found,
the **Status** control turns red and says which channel is wrong.

To list a component's control names, run this in any Text Controller:

```lua
for _, c in ipairs(Component.GetControls(Component.New("MyMeter"))) do print(c.Name) end
```

## Stereo pairs

![stereo preview](docs/preview-stereo.png)

List side-by-side channels in **Stereo Pairs** to draw each pair as one pill with
one name. The left end shows the left channel, the right end shows the right
channel, and the middle shows the level halfway between them. A solid pill means
the sides match. Each side keeps its own release and peak hold. If an entry can't
be used, those channels stay mono and **Status** says which entry is wrong.

A pill is three LEDs (left, **Stereo Blend**, right). When you copy one to a UCI,
select all three together and keep the blend in front.

## Putting it on a UCI

Open the plugin's **LEDs** page and copy the LEDs (and names, if you want them)
onto your UCI page. The script sets each LED's color live, so it looks the same
in any UCI theme. When the design starts, the debug output prints the range and
release in use.

## Development

The tests load the plugin into a mocked Q-SYS Lua environment and check the
layout and the color behavior:

```sh
pip install lupa pytest
python3 -m pytest test
python3 tools/preview.py docs/preview.svg   # render the LEDs page
```

To change the colors, edit the `SCHEMES` table near the top of the `.qplug`.
If you do, also bump `BuildVersion` in `PluginInfo` so Designer picks up the change.

## License

MIT. See [LICENSE](LICENSE).
