/**
 * The design tokens as values, for the places that cannot use a class name:
 * project avatar colours, the brand mark gradient, generated SVG and metadata.
 *
 * Keep this in step with the `@theme` block in `app/globals.css`; that file is
 * the source of truth for styling, this one mirrors it for JavaScript.
 */
export const palette = {
  midnight: "#0a0d18",
  deepNavy: "#11182a",
  elevatedNavy: "#1a2540",
  line: "#222e4a",
  lineStrong: "#33426a",

  softWhite: "#e9eefa",
  mutedBlue: "#8996b5",
  faintBlue: "#5f6b88",

  iceBlue: "#8db8ff",
  iceBlueBright: "#b6d2ff",
  iceBlueDeep: "#4f6da8",
  lavender: "#b8b5f5",
  blush: "#e7a9bc",

  success: "#86d3b2",
  warning: "#e6c58f",
  danger: "#e6909f",
  info: "#9ec5f0",
} as const;

/** Avatar tints: cool blues through lavender, one blush accent, no warm metals. */
export const projectTints = [
  palette.iceBlue,
  palette.lavender,
  palette.info,
  palette.success,
  palette.blush,
  palette.iceBlueBright,
] as const;
