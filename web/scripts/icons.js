/**
 * The mark as a phone's home-screen icon, and what tells the phone (AF-95).
 *
 * The tab icon is an inline SVG in index.html, and iOS takes no SVG for the
 * home screen: a saved page showed a screenshot or a letter tile. So the same
 * mark is drawn as PNGs, from one source, web/icons/mark.svg.
 *
 * Three things use this module. prepare-assets.js writes the icons and the
 * web app manifest into public/; vite.config.js puts the tags that name them
 * in the head of the page it builds, which is the template prerender.js fills
 * for every route; and prerender.js draws the share card with the same cells
 * and the same PNG writer. The redirecting stubs carry no tags: they are left
 * before anybody could save one.
 *
 * No service worker comes with it. One was declined (IX-39, #495), and a
 * phone does not need one to add a site to its home screen.
 */
import { readFileSync } from 'node:fs'
import { deflateSync } from 'node:zlib'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { SITE } from '../src/lib/site.js'

const web = join(dirname(fileURLToPath(import.meta.url)), '..')

// ---------------------------------------------------------------- the PNG

/* CRC-32, which is what a PNG checks each chunk with. */
const CRC = (() => {
  const table = new Int32Array(256)
  for (let n = 0; n < 256; n += 1) {
    let c = n
    for (let k = 0; k < 8; k += 1) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1
    table[n] = c
  }
  return table
})()

const crc32 = (buffer) => {
  let c = -1
  for (let i = 0; i < buffer.length; i += 1) c = CRC[(c ^ buffer[i]) & 0xff] ^ (c >>> 8)
  return (c ^ -1) >>> 0
}

const chunk = (type, data) => {
  const length = Buffer.alloc(4)
  length.writeUInt32BE(data.length)
  const body = Buffer.concat([Buffer.from(type, 'latin1'), data])
  const check = Buffer.alloc(4)
  check.writeUInt32BE(crc32(body))
  return Buffer.concat([length, body, check])
}

const channels = (hex) => [
  Number.parseInt(hex.slice(1, 3), 16),
  Number.parseInt(hex.slice(3, 5), 16),
  Number.parseInt(hex.slice(5, 7), 16),
]

/**
 * A PNG of solid rectangles — the whole of the image model this needs.
 *
 * Truecolour, eight bits, filter 0 on every scanline: the simplest encoding
 * the format defines, which is the right one for an image of a few
 * rectangles. `deflateSync` writes the zlib stream and its Adler-32, so the
 * only checksum left to compute is the chunk CRC above.
 */
export const pngOfRectangles = (width, height, background, rectangles) => {
  const stride = 1 + width * 3
  const raw = Buffer.alloc(height * stride)
  const paint = (x, y, w, h, hex) => {
    if (x < 0 || y < 0 || x + w > width || y + h > height) throw new Error(`png: ${x},${y} ${w}x${h} falls outside the canvas`)
    const [r, g, b] = channels(hex)
    for (let row = y; row < y + h; row += 1) {
      const base = row * stride + 1
      for (let column = x; column < x + w; column += 1) {
        const at = base + column * 3
        raw[at] = r
        raw[at + 1] = g
        raw[at + 2] = b
      }
    }
  }
  paint(0, 0, width, height, background)
  for (const r of rectangles) paint(r.x, r.y, r.w, r.h, r.fill)

  const ihdr = Buffer.alloc(13)
  ihdr.writeUInt32BE(width, 0)
  ihdr.writeUInt32BE(height, 4)
  ihdr[8] = 8 // bit depth
  ihdr[9] = 2 // colour type 2: truecolour
  return Buffer.concat([
    Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]),
    chunk('IHDR', ihdr),
    chunk('IDAT', deflateSync(raw, { level: 9 })),
    chunk('IEND', Buffer.alloc(0)),
  ])
}

// --------------------------------------------------------------- the mark

/**
 * The rectangles of an SVG that is nothing but rectangles, in its own units.
 * Refuses a file it would misdraw rather than drawing part of it.
 */
export function rectanglesOf(svg) {
  // Comments and opening tags in one pass, so a tag inside a comment is not
  // read as one; a comment is the match with no tag name.
  const tags = [...svg.matchAll(/<!--[\s\S]*?-->|<([a-z][\w-]*)([^>]*)>/gi)].filter(([, name]) => name && name !== 'svg')
  const other = tags.find(([, name]) => name !== 'rect')
  if (other) throw new Error(`icons: the mark holds <${other[1]}>, and only <rect> is drawn`)
  return tags.map(([, , text]) => {
    const attrs = Object.fromEntries([...text.matchAll(/([\w-]+)="([^"]*)"/g)].map((m) => [m[1], m[2]]))
    const { x = '0', y = '0', width, height, fill, ...rest } = attrs
    const extra = Object.keys(rest)
    if (extra.length > 0) throw new Error(`icons: a <rect> in the mark sets ${extra.join(', ')}, which is not drawn`)
    if (!/^#[0-9a-f]{6}$/i.test(fill ?? '')) throw new Error(`icons: a <rect> in the mark is filled ${fill}, not #rrggbb`)
    const r = { x: Number(x), y: Number(y), w: Number(width), h: Number(height), fill }
    if (![r.x, r.y, r.w, r.h].every(Number.isInteger)) throw new Error('icons: a <rect> in the mark is off the whole-number grid')
    return r
  })
}

// The first rectangle is the field the cells sit on; it covers the whole box.
const [field, ...cells] = rectanglesOf(readFileSync(join(web, 'icons', 'mark.svg'), 'utf8'))

/** The mark's box is this many units a side. */
export const MARK_GRID = field.w
export const MARK_FIELD = field.fill
export const MARK_CELLS = cells

/**
 * The mark at `size` pixels, opaque, its box `scale` pixels to the unit and
 * centred. Every cell has to land on whole pixels, since nothing here blends
 * an edge: at 8 units a cell, `scale` is a multiple of an eighth, and the box
 * and the canvas differ by an even number.
 */
const icon = (size, scale) => {
  const inset = (size - MARK_GRID * scale) / 2
  return pngOfRectangles(
    size,
    size,
    MARK_FIELD,
    cells.map((c) => ({ x: inset + c.x * scale, y: inset + c.y * scale, w: c.w * scale, h: c.h * scale, fill: c.fill })),
  )
}

/**
 * The icon files. The cells run to the edge, as the tab icon's do, except on
 * the maskable one: Android crops that to a shape of its own and promises
 * only the circle across the middle 80 %, so the mark is 288 px of the 512,
 * whose corners are 204 px from the centre, inside the circle's 205.
 */
export const APPLE_ICON = { file: 'apple-touch-icon.png', size: 180, scale: 180 / 32 }
export const MANIFEST_ICONS = [
  { file: 'icon-192.png', size: 192, scale: 6, purpose: 'any' },
  { file: 'icon-512.png', size: 512, scale: 16, purpose: 'any' },
  { file: 'icon-maskable-512.png', size: 512, scale: 9, purpose: 'maskable' },
]

/** Every icon as [file name, bytes]. */
export const iconFiles = () => [APPLE_ICON, ...MANIFEST_ICONS].map(({ file, size, scale }) => [file, icon(size, scale)])

// --------------------------------------------- the manifest and the tags

/**
 * The page's ground in each theme, read from tokens.css. It is what the
 * masthead is tinted with, so the browser's own bar meets the page's top.
 */
export function groundColours(css = readFileSync(join(web, 'src', 'styles', 'tokens.css'), 'utf8')) {
  const ground = (selector) => {
    const start = css.indexOf(`\n${selector} {`)
    const found = start < 0 ? null : /^\s*--bg:\s*(#[0-9a-f]{6});/im.exec(css.slice(start, css.indexOf('\n}', start)))
    if (!found) throw new Error(`icons: tokens.css sets no --bg as #rrggbb under ${selector}`)
    return found[1]
  }
  return { light: ground(':root'), dark: ground(":root[data-theme='dark']") }
}

export const MANIFEST_FILE = 'manifest.webmanifest'

/**
 * The web app manifest. It takes one colour where the page has two, so it
 * takes the light theme's; the theme-color tags carry both. The icons are
 * named relative to the manifest, which is beside them.
 */
export const webManifest = (base = '/') => ({
  name: SITE,
  short_name: SITE,
  start_url: base,
  display: 'standalone',
  background_color: groundColours().light,
  theme_color: groundColours().light,
  icons: MANIFEST_ICONS.map(({ file, size, purpose }) => ({
    src: file,
    sizes: `${size}x${size}`,
    type: 'image/png',
    purpose,
  })),
})

/** The tags every page's head carries, as vite's transformIndexHtml takes them. */
export const headTags = (base = '/') => {
  const { light, dark } = groundColours()
  return [
    { tag: 'link', attrs: { rel: 'manifest', href: `${base}${MANIFEST_FILE}` } },
    { tag: 'link', attrs: { rel: 'apple-touch-icon', href: `${base}${APPLE_ICON.file}` } },
    { tag: 'meta', attrs: { name: 'apple-mobile-web-app-title', content: SITE } },
    // components/Theme.jsx rewrites `media` when a reader picks a theme.
    { tag: 'meta', attrs: { name: 'theme-color', media: '(prefers-color-scheme: light)', content: light } },
    { tag: 'meta', attrs: { name: 'theme-color', media: '(prefers-color-scheme: dark)', content: dark } },
  ]
}
