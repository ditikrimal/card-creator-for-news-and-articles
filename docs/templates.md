# Authoring a template

A template is a JSON file in `backend/app/templates/definitions/`. In
development the registry watches the directory, so saving the file is enough —
no restart, no rebuild.

The layout engine is a small vertical/horizontal flow solver. You describe a
tree of nodes; it measures them, distributes leftover space, and emits a render
plan. You never write coordinates.

---

## File shape

```jsonc
{
  "id": "breaking",                   // must be unique; the URL-safe key
  "name": "Breaking news",            // shown in the picker
  "description": "One line, plain language, about when to reach for this.",
  "tags": ["urgent", "politics"],
  "order": 10,                        // sort position in the picker

  "fontRoles": {                      // optional: pins fonts for this template
    "display": "noto-serif-devanagari"
  },

  "defaults": {                       // applied only to untouched controls
    "category": "ब्रेकिंग",
    "image": { "brightness": 0.96 }
  },

  "tokens": {                         // the template's colour vocabulary
    "surface": "#0B1220",
    "ink": "#FFFFFF",
    "muted": "#94A3B8",
    "accent": "@brand.accent",
    "hairline": "@ink/14"
  },

  "canvas": {
    "background": "@surface",
    "margin": 0,                      // outer inset; 0 for full-bleed layouts
    "safeArea": 40,                   // what the studio's "Safe area" guide draws
    "radius": 20,
    "adRadius": 18,                   // corner radius of the advertisement frame
    "adGap": 26,                      // gap between the design and the banner
    "adScale": 1.0                    // >1 raises the advertisement height ceiling
  },

  "root": { "type": "stack", "children": [ /* ... */ ] }
}
```

## Colours

Never hardcode a brandable colour. Write a token:

| Form              | Meaning                                        |
| ----------------- | ---------------------------------------------- |
| `@accent`         | a token from this template's `tokens`          |
| `@ink/40`         | that token at 40% alpha                        |
| `@brand.primary`  | straight from the selected brand preset         |
| `#0B1220`         | a literal, for genuinely template-specific ink |
| `"none"`          | transparent (e.g. an outlined badge)           |

Resolution order is **template token → brand preset → literal**. Brand colours
are not user-editable, so a template that writes `@accent` renders correctly for
every newsroom without any per-brand branching.

Tokens may point at other tokens (`"accent": "@brand.accent"`); cycles resolve
to transparent rather than hanging.

## Sizing

Every node takes a `height` (and, inside a `row`, a `width`):

| Value      | Behaviour                                              |
| ---------- | ------------------------------------------------------ |
| omitted    | `auto` — sized by its own content                      |
| a number   | pixels **at a 1350px-tall canvas**, scaled for others  |
| `"flex"`   | absorbs the leftover space (`flex` weights it)         |
| `"fill"`   | (row children only) match the row's height             |

Fixed heights and `min_height` are proportions in disguise: they are multiplied
by `canvas height / 1350`. A literal 740px hero minimum would be taller than an
entire 720px YouTube thumbnail, so one template survives every preset. Type
sizes get the preset's own `type_scale` on top of that.

**Give each template exactly one `flex` node**, normally the hero photo. It is
what absorbs a taller headline or an enabled advertisement. Pair it with
`min_height` so it never collapses.

If the fixed content still cannot fit, the engine re-runs the whole layout at
successively tighter densities, trimming whitespace faster than type. Templates
do not need to handle that themselves.

## Nodes

### `stack` — vertical container

```jsonc
{
  "type": "stack",
  "gap": 16,
  "padding": [24, 32],          // number, [v,h], [t,h,b] or [t,r,b,l]
  "background": "@surface",
  "radius": 16,
  "alignItems": "stretch",      // start | center | end | stretch
  "children": []
}
```

### `row` — horizontal container

Same options plus `justify`: `start` | `center` | `end` | `between`.
Children size by `width`; `"flex"` children share what is left.

### `text`

```jsonc
{
  "type": "text",
  "field": "headline",          // or "brand.website", or "text": "literal"
  "family": "display",          // display | body | meta, or a font family key
  "weight": 800,                // 400-900
  "size": [44, 90],             // [min, max] to auto-fit, or a single number
  "max_lines": 3,
  "line_height": 1.14,
  "tracking": -0.004,           // em fraction; ignored on Devanagari
  "align": "left",              // left | center | right
  "color": "@ink",
  "transform": "upper",         // upper | lower
  "hide_if_empty": true,        // false + "placeholder" shows guide text
  "placeholder": "शीर्षक लेख्नुहोस्",
  "balance": true
}
```

Bindable fields: `headline`, `category`, `date_text`, `footer_text`, and
`brand.*` (`organization_name`, `website`, `tagline`, `phone`).

There is no subheadline. Roughly nine posts in ten carry a single headline, so
the field was removed and the space given to the headline instead — every
template sets a `size` range topping out between 96 and 124px.

### `badge` — a pill or chip

```jsonc
{
  "type": "badge",
  "field": "category",
  "width": "auto",
  "fill": "@accent",            // "none" for an outline-only chip
  "color": "#FFFFFF",           // omitted: auto-picked for contrast
  "radius": 999,
  "padding": [11, 20],
  "border": { "color": "@ink/20", "width": 1 }
}
```

A long label shrinks its own type rather than blowing out the row.

### `image`

```jsonc
{
  "type": "image",
  "source": "hero",             // hero | logo | ad
  "height": "flex",
  "flex": 1,
  "min_height": 340,
  "fit": "cover",               // cover (crops to fill) | contain (never crops)
  "radius": 20,
  "optional": true,             // hide the node when there is no asset
  "placeholderText": "तस्बिर थप्नुहोस्",
  "plate": {                    // solid chip behind a contained image
    "fill": "#FFFFFF",          // for wordmark logos on a dark template
    "radius": 12,
    "padding": [12, 18, 12, 18]
  },
  "scrim": { "strength": 0.8, "height": 0.42, "from": "bottom" },
  "overlays": [                 // one group per anchor
    { "padding": 30, "align": "start", "children": [] },   // masthead, date
    { "padding": 40, "align": "end", "children": [] }      // headline
  ]
}
```

A photo usually needs content at both ends -- the masthead and date at the top,
the headline at the bottom -- so `overlays` takes a list, each entry with its
own `align` and `padding`. `overlay` (singular) is still valid shorthand for a
single group.

`cover` respects the design's focal point. `scrim` lays a gradient over the
photo so overlaid text stays legible.

`plate` exists because newsroom wordmarks are drawn for white paper: composited
straight onto a dark template their darker elements lose contrast. Setting the
logo on a light chip reproduces the brand colours exactly as their owner
intended, which is what print and broadcast do with the same problem.

The logo box you declare is multiplied by the brand's `logo_scale`, so a
stacked, nearly square lockup and a wide wordmark can carry the same visual
weight from one template.

### `rule`, `spacer`

```jsonc
{ "type": "rule", "thickness": 6, "width": 104, "radius": 3, "color": "@accent" }
{ "type": "spacer", "size": 26 }
```

`width` may be a number or `"fill"`. Spacers shrink under density pressure.

### Common options

- `selfAlign` — `start` | `center` | `end`, positions the node across its parent.
- `visible_if` — a design field path, e.g. `"ad.enabled"` or `"!image_asset_id"`.
  Hides the whole subtree.

## What the operator can override

Two controls reach into a template from the studio:

* **Headline size** scales the size the fitter *landed on*, not the ceiling you
  authored. A headline is usually limited by width rather than by `size[1]`, so
  lowering the ceiling would often change nothing.
* **Advanced colours** replace the `accent`, `ink`, `surface`, `muted` and
  `hairline` tokens. Anything written as a literal hex is immune -- which is the
  point: pin a literal only where the colour carries meaning.

## Brands

Never hardcode a masthead. `{"type": "image", "source": "logo"}` resolves to the
selected brand's committed logo, and `@accent` / `@brand.primary` resolve to its
palette. A template that writes tokens serves every newsroom; one that writes
hex values serves exactly one.

Pin a literal only where the colour carries meaning rather than identity — the
breaking-news bar is `#E00512` because an alert is red regardless of who is
publishing it.

## Advertisements

Do not put an advertisement in your template. `compose.py` grafts it on for all
three positions automatically. Just make sure a `flex` node exists so there is
something to yield the space, and set `adRadius` / `adGap` so the frame matches
your template's shape language. Raise `adScale` if the layout is meant to give
advertising more room.

## Checklist before shipping a template

Run `python scripts/render_samples.py` and confirm:

- [ ] A one-word headline and a 150-character Nepali headline both look right.
- [ ] No `content-overflow` warning with a headline, category, date and photo.
- [ ] It survives no photo and no category.
- [ ] Both brands look right — check the logo on your background.
- [ ] The advertisement fits in all three positions.
- [ ] Nothing important crosses the safe area (`Safe area` toggle in the studio).
- [ ] It is legible in the studio's **In feed** view, not just at full size.

Then run `python scripts/verify_runtime.py` and `python scripts/check_parity.py`
to confirm the template renders everywhere and that the preview and the export
still agree.
