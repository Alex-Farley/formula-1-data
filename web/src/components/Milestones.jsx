import { Link } from 'react-router-dom'
import { milestones } from '../queries/milestones.js'

/**
 * A race's milestones (PD-42), as queries/milestones.js words them: a line
 * each, the name a link to the page whose count it is. Nothing at all where
 * there are none. On a race page and in home's last-race panel;
 * scripts/prerender.js writes the same list (milestonesHtml).
 */
export default function Milestones({ rows }) {
  const lines = milestones(rows)
  if (lines.length === 0) return null
  return (
    <ul className="milestones">
      {lines.map((line) => (
        <li key={line.key}>
          {line.before}
          <Link to={line.to}>{line.name}</Link>
        </li>
      ))}
    </ul>
  )
}
