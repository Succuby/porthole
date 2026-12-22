# Porthole skin format (version 1)

A skin is one JSON file. Coordinates are screen pixels on the 320×480 portrait screen, (0, 0) top left.
Widgets are drawn in order: later ones on top.

```json
{
  "porthole": 1,
  "name": "My skin",
  "background": { "color": "#06101f", "image": "data:image/gif;base64,...", "fit": "fill" },
  "widgets": [ ... ]
}
```

Pictures (`background.image`, sticker `src`) are `data:` URLs (the skin maker embeds them) or file paths
relative to the app folder. PNG, JPG, WEBP and animated GIF work. `fit` is `fill` (cover, crops edges),
`fit` (whole picture) or `stretch`.

## bar

| key | value |
|---|---|
| `metric` | `cpu`, `gpu`, `ram`, `vram`, `gpu_temp` (0–100 °C) |
| `x`, `y`, `w`, `h` | the bar's box |
| `dir` | `h` (fills to the right) or `v` (fills upwards) |
| `style` | `solid`, `rounded`, `segments` (+ `segments`: count, 2–60) |
| `color`, `track` | filled and empty colour, `#rrggbb` |
| `autocolor` | `true`: green under 60 %, amber under 85 %, red above |
| `outline` | `#rrggbb` or empty |
| `label`, `show_label`, `show_value` | text line above the bar: label left, value right |
| `text`, `font`, `size`, `shadow` | that line's colour, font (`pixel`, `clean`, `serif`, `mono`), size in px, drop shadow |

## text

| key | value |
|---|---|
| `source` | `clock`, `clock_s`, `clock12`, `day`, `date`, `cpu`, `gpu`, `ram`, `vram`, `gpu_temp`, `cpu_ghz`, `ram_used`, `vram_used`, `down`, `up`, `custom` |
| `text` | the words, for `custom` |
| `x`, `y`, `w`, `h` | box; the text is centred vertically in it |
| `align` | `left`, `center`, `right` |
| `color`, `font`, `size`, `shadow` | as above |

## image (sticker)

| key | value |
|---|---|
| `src` | picture or GIF |
| `x`, `y`, `w`, `h`, `fit` | box and fit |
