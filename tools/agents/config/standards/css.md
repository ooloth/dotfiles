# CSS

Styles carry their weight when a value's name says where it may legally be
used, a page stays legible at any viewport width and any reader's font size,
and nothing moves that the reader did not ask to have move.

## Must

**Every colour pair meets WCAG AA at the size it is actually rendered.**
Normal text clears 4.5:1. Text at or above 24px, or 19px bold, clears 3:1.
Non-text indicators — focus rings, control boundaries, status marks, chart
keys — clear 3:1. The ratio is measured against the background the element
actually composites onto, which is not always the one named nearest it in the
stylesheet.

**A layout that passes only because its text is oversized is treated as
failing.**
Meeting 3:1 through the large-text exemption is a property of the type scale,
not of the palette. When a page depends on it globally, the palette is the
defect: any later reduction in font size silently breaks contrast everywhere
at once.

**Contrast ratios stated in comments are measured against the surface the
element sits on.**
A figure quoted from memory, carried over from an earlier design, or measured
against a background the text never touches is worse than no figure, because
it stops the next reader from checking.

**No content is placed where it cannot be scrolled to.**
An element wider than its centring container overflows both edges; the browser
provides no scrollbar for the leading edge, so that half is unreachable at any
viewport size.

**Colour is not the only carrier of meaning.**
State, category and validity are conveyed by text, shape, position or icon as
well as hue. A reader who cannot distinguish the hues loses nothing.

**Motion respects `prefers-reduced-motion`.**
Animation and transition are reduced or removed when the operating system asks
for it. Indefinite animation on page furniture is absent regardless of the
setting: it reflows its own layout on every frame and holds attention that
belongs to the content.

**Keyboard focus is visible on every focusable element.**
Focus indicators are not suppressed without replacement, and an indicator is
not the same colour as the surface behind it.

## Should

**Colour, type, spacing and radius values come from named custom properties.**
Literals repeated across a sheet cannot be retuned as a set, and a value's
meaning is only recoverable by searching for its other uses.

**Token names state the role a value plays, not the value itself.**
`--color-link` travels its own constraint to the call site; `--blue-500` does
not. A value whose contrast permits only non-text use has no token named as
though it could be a text colour — the name is the enforcement mechanism,
since nothing else checks.

**Font sizes are expressed in `rem`.**
A reader who has raised their browser's default font size gets a page that
grows with it. `em` compounds through nesting, so a size becomes a function of
where the element sits rather than of what it is.

**Layout width is constrained by `max-width` rather than fixed `width`.**
A fixed width cannot shrink below itself, which is what turns a narrow viewport
into overflow instead of reflow.

**`box-sizing: border-box` is set globally.**
Under `content-box`, `width` and `padding` compose into a size neither states,
and the discrepancy surfaces as overflow or as an unexplained scrollbar.

**Interactive states do not reduce contrast.**
A hover, focus or active state leaves text at least as readable as its resting
state. A hover that lightens text against a light surface inverts the
affordance it is meant to signal.

**Values that exist to satisfy a constraint carry the constraint in a
comment.**
A magic opacity, a specific offset, or a colour chosen a shade off the obvious
one records what would break if it changed. Comments state the reason, not the
computation.

**A change that moves or splits style rules without meaning to change any page
is checked by comparing every element's computed style between the old and new
builds.**
Pages are served from both builds against the same data at the same viewport,
and the computed style of each element is recorded and compared element by
element, so a difference names the element and the property a reviewer can
trace to the rule that moved. A pixel diff of screenshots also flags font
loading and relative times, which hide a moved rule among them, and no unit test
sees cascade order, because test environments rarely load the stylesheet. The
comparison covers states a page reaches after input, such as a form with an
answer typed in, and both captures drive the page into the same state, since a
state reached in one capture and not the other reads as a change in style.

**A change made to match a reference design records, for each area, how its
computed styles differ from the reference's, and the reason for each
difference it keeps.**
Paired elements of the reference and the page, such as a card, a table header
cell and a button, are read at the same viewport widths and compared property
by property: font size, weight, line height, colour, background, padding,
margin, border, radius and shadow. The two pages usually show different data,
so a pixel diff of screenshots flags rows and labels that are not style at
all, while a comparison of computed styles names the element and the property.
Screenshots of both side by side still show what no property list does, such
as how a whole area is laid out. Each area is compared as it is built rather
than once at the end, since a difference in a shared piece, found late, is
found under every area built on it. A difference kept on purpose, such as a
darker shade where the reference's text fails contrast, is named with its
reason in the change.

**Classes copied from a reference built on another major version of a utility
framework are translated to the version the page runs.**
A major version renames utilities and retunes their values, so a class list
copied unchanged reads as identical and renders differently. Tailwind 4's
`shadow-xs` is `0 1px 2px 0 rgb(0 0 0 / 0.05)`, the value Tailwind 3's
`shadow-sm` had, and Tailwind 4 defines its colours in OKLCH, so its
`blue-600` is a more saturated blue than Tailwind 3's (Tailwind 4.3.5's
`theme.css`, read 2026-12-04). The change names the version the reference was
built with, and the comparison of computed styles above is what shows a class
that was not translated.

**A part of the page that waits on data draws at its final size before the
data arrives, so its arrival moves nothing.**
A part that renders nothing, or a one-line placeholder, until its answer
arrives grows when the answer lands and pushes everything below it down, so a
reader about to click finds the target has moved. Each part reserves its final
size while it loads: its frame, heading and labels drawn as they will be, with
the values left blank. Where the final size depends on the data, such as a
table's row count, the part takes a fixed height and scrolls inside it. A part
that keeps its previous answer on screen while a new one loads, dimmed and
marked busy, moves nothing on a change either. A "Loading…" message waits
about a second, so a quick answer never flashes one. The cumulative layout
shift of a load with every answer delayed is 0, measured in a browser, because
test environments draw no layout. Seen 2026-12-05 in a work dashboard, which
scored 0.06 to 0.30 on load until every section drew its frame, and 0 after.

## Consider

**`color-scheme` is declared to match the palettes that actually exist.**
Claiming a scheme the sheet cannot honour leaves the user agent painting form
controls for a theme the rest of the page contradicts.

**Logical properties are used where the content may be translated.**
`padding-inline`, `margin-block` and `inset-inline-start` survive a
right-to-left locale; their physical equivalents silently do not.

**A global stylesheet is split when bare element selectors begin reaching
across components.**
Selectors like `button`, `table` and `input` at the top level apply to markup
their author never saw, so a component cannot be reasoned about from its own
file.

**Repeated markup-and-style pairs become components rather than repeated
class names.**
A pattern applied by hand in several places drifts in one of them.

## In scope

- Stylesheets and style blocks
- Inline style attributes and CSS-in-JS declarations
- Design token definitions
- Markup insofar as it carries classes, ARIA state used by selectors, or
  structural elements the layout depends on

## Out of scope

- Generated or vendored stylesheets
- Framework resets adopted wholesale and not modified
- Visual and brand judgment: which hue, which typeface, how much whitespace
