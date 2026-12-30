import { useState } from 'react'
import { Link } from 'react-router-dom'
import { THUMB_WIDTH, attribution, canShow, fileLinkName, fileTitle, photoAlt, thumbUrl } from '../lib/commons.js'
import { UNCHECKED_MARK } from '../lib/site.js'
import { PHOTO_OUTLINE_BY } from '../lib/outline.js'
import { Confidence } from './Page.jsx'

/**
 * A photograph from Wikimedia Commons, with its credit.
 *
 * THE CREDIT IS NOT OPTIONAL. The database stores no pixels — 602 rows of
 * file name, licence, photographer and description page, and sixteen
 * different licence strings between them. Almost all of those licences
 * require attribution, so the caption is built into this component rather
 * than left to each caller to remember, and nothing else in the app is
 * allowed to render a Commons file — web/test/conventions.mjs reads the source and
 * fails if a second <img> or a second thumbUrl() call appears anywhere else.
 *
 * IT FAILS CLOSED. An image with nobody to credit, or with no licence to
 * name, is not rendered at all. Displaying it would be the licence breach;
 * omitting it costs a photograph. The build already refuses such a file, so
 * this branch should be unreachable — which is the point. It is what keeps it
 * unreachable if the build's rule ever loosens.
 *
 * `name_matches = 0` means the file name does not name the subject. Most such
 * photographs are still right — filed under the driver rather than the car —
 * but nothing in the database can say which are not: a model has looked at
 * them (image_looks) and can see that a car is there, not which. They are all
 * held at `unverified`, and this says so on the picture rather than in a
 * footnote.
 */
/**
 * The address to draw a row's photograph from, and what to do when it fails.
 *
 * The stored `thumb_url` first (VD-23). The harvest fetched every one before
 * writing it, but Commons can move a file after that, and a picture that
 * would still arrive through Special:FilePath is not a failure: `retry()`
 * switches to that address once and returns true, and returns false when
 * there is nothing left to try. Both surfaces that draw a Commons file - this
 * component and the cars gallery's card - take it from here, so they cannot
 * disagree about how many tries a photograph gets.
 */
export function useThumbSrc(image, width) {
  const [refused, setRefused] = useState(null)
  const direct = thumbUrl(image, width)
  const fallback = thumbUrl(image, width, { direct: false })
  const src = refused === direct ? fallback : direct
  const retry = () => {
    if (src !== direct || direct === fallback) return false
    setRefused(direct)
    return true
  }
  return [src, retry]
}

/**
 * `alt` is for a figure that names its subject without a visible caption - the
 * circuit page's photograph, beside a heading that already names the place
 * (VD-62). Where a caption is given and no alt, the caption is the alt.
 *
 * `trace` is F1DB's outline drawn over a circuit's aerial photograph
 * (AF-177), as photoOutline() in lib/outline.js returns it. The drawing is
 * F1DB's, so the caption credits it beside the photograph's own credit, and
 * the line is decoration to the alt, which says it is there.
 *
 * `captionTo` makes the caption a link to the page of what the photograph is
 * of - a strip's car (IA-24) - and is given only where that page is one
 * page. The alt is still the caption's words.
 */
export default function CommonsImage({ image, width = THUMB_WIDTH, caption, alt, showCheck = true, trace = null, captionTo }) {
  // Loading, arrived, or failed: three states that used to look the same -
  // a sunk grey box - for the seconds a Commons thumbnail takes to arrive,
  // and for ever when it does not. The box now says which it is.
  const [state, setState] = useState('loading')
  const [src, retry] = useThumbSrc(image, width)
  if (!image?.file_name) return null

  if (!canShow(image)) return null
  const credit = attribution(image)
  const licence = (image.licence ?? '').trim()

  const unchecked = showCheck && image.name_matches === 0
  // A photograph a Commons category supplied rather than an article (AF-56)
  // says so, with the rung's own pill, linked to the ladder that defines it:
  // the rung vouches for it less strongly than for an article's choice.
  const catalogued = image.route === 'category'

  const picture = (
    <img
      src={src}
      alt={photoAlt(image, alt ?? caption)}
      width={image.width || undefined}
      height={image.height || undefined}
      loading="lazy"
      decoding="async"
      onLoad={() => setState('ready')}
      onError={() => retry() || setState('failed')}
      style={image.width && image.height ? { aspectRatio: `${image.width} / ${image.height}` } : undefined}
    />
  )

  return (
    <figure className="photo" data-state={state}>
      {trace ? (
        <div className="photo-frame">
          {picture}
          <svg
            className="photo-trace"
            viewBox={`0 0 ${trace.width} ${trace.height}`}
            preserveAspectRatio="xMidYMid meet"
            aria-hidden="true"
            focusable="false"
          >
            <path className="photo-trace-casing" d={trace.d} transform={trace.transform} />
            <path className="photo-trace-line" d={trace.d} transform={trace.transform} />
          </svg>
        </div>
      ) : (
        picture
      )}
      {state === 'failed' && (
        <p className="photo-failed" role="status">
          The photograph did not arrive from Wikimedia Commons. It is still there:{' '}
          <a href={image.description_url} target="_blank" rel="noreferrer noopener">
            open the file page
          </a>
          .
        </p>
      )}
      <figcaption>
        {/* The subject, above the credit: which car this is, where the page
            is showing several (VD-33). A class rather than an inline style so
            that scripts/prerender.js can write the same figure, link and
            all (IA-24). */}
        {caption && <div className="photo-subject">{captionTo ? <Link to={captionTo}>{caption}</Link> : caption}</div>}
        <a href={image.description_url} target="_blank" rel="noreferrer noopener" aria-label={fileLinkName(image)}>
          {fileTitle(image.file_name)}
        </a>
        {' · '}
        {credit}
        {' · '}
        {image.licence_url ? (
          <a href={image.licence_url} target="_blank" rel="noreferrer noopener">
            {licence}
          </a>
        ) : (
          licence
        )}
        {trace && (
          <>
            {' · '}
            {PHOTO_OUTLINE_BY}
          </>
        )}
        {unchecked && (
          <>
            {' · '}
            <span className="pill pill-unverified">{UNCHECKED_MARK}</span>
          </>
        )}
        {catalogued && (
          <>
            {' · '}
            <Confidence value={image.confidence} />
          </>
        )}
      </figcaption>
    </figure>
  )
}
