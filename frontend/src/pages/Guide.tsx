/**
 * Guide: how Aircrop works, in the app itself. Document layout (contents on
 * the left, sections on the right). Each section lists the roles it is for,
 * so every user reads only what applies to them.
 */
/* eslint-disable react/jsx-key -- the JSX arrays below are content passed to
   <Table>/<Steps>, which key every item when they render it. */
import { useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import type { Role } from '../api'
import { ROLE_LABEL, useAuth } from '../auth'
import Icon from '../components/Icon'
import type { IconName } from '../components/Icon'

interface Section {
  id: string
  title: string
  icon: IconName
  roles: Role[]
  body: ReactNode
}

const ALL: Role[] = ['super_admin', 'agronomist', 'operator', 'farmer']
const STAFF: Role[] = ['super_admin', 'agronomist']
const FLEET: Role[] = ['super_admin', 'agronomist', 'operator']

const K = ({ children }: { children: ReactNode }) => (
  <kbd className="mono mx-0.5 px-1 text-[11.5px]" style={{ border: '1px solid var(--border-strong)', borderRadius: 2, background: 'var(--inset)' }}>
    {children}
  </kbd>
)
const P = ({ children }: { children: ReactNode }) => <p className="mb-3 leading-relaxed">{children}</p>
const Steps = ({ items }: { items: ReactNode[] }) => (
  <ol className="mb-3 space-y-1.5">
    {items.map((it, i) => (
      <li key={i} className="flex gap-2.5 leading-relaxed">
        <span className="mono flex h-5 w-5 flex-none items-center justify-center text-[11px]"
          style={{ border: '1px solid var(--border-strong)', borderRadius: 2, color: 'var(--muted)' }}>{i + 1}</span>
        <span>{it}</span>
      </li>
    ))}
  </ol>
)
const Note = ({ children, tone }: { children: ReactNode; tone?: 'warn' }) => (
  <p className={`alert mb-3 ${tone === 'warn' ? 'alert-warn' : ''}`} style={tone ? undefined : { background: 'var(--select-dim)', color: 'var(--on-select-dim)', borderColor: 'transparent' }}>
    <Icon name={tone === 'warn' ? 'alert' : 'info'} size={14} /> <span>{children}</span>
  </p>
)
const Table = ({ head, rows }: { head: string[]; rows: ReactNode[][] }) => (
  <div className="panel mb-3 overflow-x-auto">
    <table className="table">
      <thead><tr>{head.map((h) => <th key={h}>{h}</th>)}</tr></thead>
      <tbody>{rows.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j}>{c}</td>)}</tr>)}</tbody>
    </table>
  </div>
)

const SECTIONS: Section[] = [
  {
    id: 'start', title: 'Getting started', icon: 'info', roles: ALL,
    body: (
      <>
        <P>
          Aircrop checks crop health from drone and field photos. A detector finds healthy and stressed
          plants, the weather on the day of capture is added, and a report with recommendations is written
          for the farmer. Drone surveys can be planned and flown from the same app, on real or simulated drones.
        </P>
        <Table head={['Role', 'Does']} rows={[
          [ROLE_LABEL.agronomist, 'Manages farmers and their fields, runs analyses, reads and shares reports, plans flights.'],
          [ROLE_LABEL.operator, 'Flies drone surveys over any field and runs simulation scenarios. Sees no reports.'],
          [ROLE_LABEL.farmer, 'Reads the reports made for their own fields and downloads the PDFs.'],
          [ROLE_LABEL.super_admin, 'Sees everything, creates agronomists and flight operators.'],
        ]} />
        <P>
          The rail on the left holds the pages you can use. The top bar shows where you are; each part of the
          path is a link back. Press <K>Ctrl</K><K>K</K> anywhere to jump to a page or run a command, and{' '}
          <K>T</K> to switch between light and dark. The status bar at the bottom shows whether you are online.
        </P>
      </>
    ),
  },
  {
    id: 'overview', title: 'Overview', icon: 'analytics', roles: STAFF,
    body: (
      <>
        <P>The home page for agronomists and admins. Everything on it comes from your own fields and analyses.</P>
        <Table head={['Block', 'Shows']} rows={[
          ['Key figures', 'Fields, hectares, analyses this month against last month, fields under stress, drones online.'],
          ['Field health by month', 'Finished analyses per month, split by verdict. Hover a bar for the numbers; click it to open that month in Reports. "Table" shows the same data as a table.'],
          ['Needs attention', 'Fields whose latest analysis is stressed, worst first.'],
          ['Setup gaps', 'Fields without a boundary (they cannot be flown) or never analysed.'],
          ['Recent activity', 'The latest analyses and their verdicts.'],
        ]} />
      </>
    ),
  },
  {
    id: 'projects', title: 'Farmers and fields', icon: 'projects', roles: ['agronomist'],
    body: (
      <>
        <P>A project is a farmer you manage. Each farmer has fields ("lands"), and each field has its own analyses, map and orthomosaics.</P>
        <Steps items={[
          <>In <Link to="/projects" className="underline">Projects</Link>, click <b>New project</b> and give the farmer a name, a username and a temporary password. They use these to read their reports.</>,
          <>Open the farmer and click <b>Add land</b>: name, crop and location.</>,
          <>Open the field, go to <b>Map &amp; boundary</b>, and use the polygon tool (top-right of the map) to trace it. Drag the corners to adjust, then <b>Save boundary</b>. The area is computed for you.</>,
        ]} />
        <Note>A field needs a boundary before drones can survey it: flight lines are planned inside it.</Note>
      </>
    ),
  },
  {
    id: 'analysis', title: 'Running an analysis', icon: 'health', roles: ['agronomist'],
    body: (
      <>
        <Steps items={[
          <>Open a field, tab <b>Analyses</b>.</>,
          <>Drop drone or field photos on the upload area, or click it to choose files. Add as many as you like: they become one report. You can also add a sample photo to try it out.</>,
          <>Optionally set the date and time the photos were taken. If the photos carry it (EXIF), it is read from them, along with the GPS position.</>,
          <>Click <b>Analyze</b>. A panel follows the steps: upload, crop-health detection, weather at capture, report, PDF.</>,
        ]} />
        <P>You can close the panel at any time: the analysis keeps running and appears in the history when it is done. Click any row of the history to open its report again.</P>
      </>
    ),
  },
  {
    id: 'reading', title: 'Reading a report', icon: 'report', roles: ['agronomist', 'farmer', 'super_admin'],
    body: (
      <>
        <Table head={['Part', 'Meaning']} rows={[
          ['Verdict', <><span className="pill pill-green">Healthy</span>, <span className="pill pill-warn">Stressed</span> or <span className="pill">No detection</span> (no plant found in the photos).</>],
          ['Confidence', 'How sure the detector is, averaged over its detections.'],
          ['Regions', 'How many plant regions were found healthy and stressed. The stressed share is the bar under the verdict.'],
          ['Summary and recommendations', 'What was found and what to do, in plain language.'],
          ['Annotated images', 'Each photo with the detections drawn on it. Click one to open it full size.'],
          ['Detections', 'Every detection with its class and confidence.'],
          ['Conditions at capture', 'Location and the weather of that day: temperature, humidity, rain, wind.'],
          ['Method', 'Which model produced the verdict.'],
        ]} />
        <Note tone="warn">If the method says "Placeholder (model unavailable)", the verdict is not a real detection. Do not act on it; ask your administrator.</Note>
        <P>The PDF button downloads the same report, ready to send or print.</P>
      </>
    ),
  },
  {
    id: 'reports', title: 'Reports archive', icon: 'report', roles: ['agronomist', 'farmer', 'super_admin'],
    body: (
      <P>
        <Link to="/reports" className="underline">Reports</Link> lists every analysis, newest first. Filter by
        verdict with the buttons, or by field name with the search box. A month opened from the Overview chart
        shows as a blue tag; click its cross to remove it.
      </P>
    ),
  },
  {
    id: 'ortho', title: 'Orthomosaics', icon: 'orthomosaic', roles: STAFF,
    body: (
      <>
        <P>An orthomosaic stitches all the photos of one flight into a single map of the field, made with WebODM.</P>
        <Steps items={[
          <>Open a field, tab <b>Orthomosaics</b>.</>,
          <>Drop the whole flight's photos: at least 2, usually dozens to hundreds, with overlap between them.</>,
          <>Choose <b>Fast orthophoto</b> for a quick map, or the full preset to add elevation models and a 3D model. Then <b>Build orthomosaic</b>.</>,
          <>When the run finishes, the map appears over the satellite view and the downloads become available: GeoTIFF, PNG, MBTiles, elevation models, point cloud and the processing report.</>,
        ]} />
        <Note>Orthomosaics need the WebODM service; if it is not running, the tab says so.</Note>
      </>
    ),
  },
  {
    id: 'fleet', title: 'Flying a survey', icon: 'drone', roles: FLEET,
    body: (
      <>
        <Steps items={[
          <>Open <Link to="/fleet" className="underline">Fleet</Link>, tab <b>Mission</b>, and pick the field.</>,
          <>Set the altitude, overlaps and speed. The flight lines update on the map, with the area, image resolution (cm per pixel), photo count and duration.</>,
          <>Select the drones to fly: only drones marked <span className="pill pill-green">ready</span> can be chosen. The field is split between them.</>,
          <>Click <b>Launch survey</b>. Each drone takes off as soon as it is ready, flies its strip while taking photos, then returns home.</>,
        ]} />
        <Table head={['Setting', 'Effect']} rows={[
          ['Altitude', 'Higher covers more ground per photo and flies faster, at a coarser resolution.'],
          ['Side / front overlap', 'More overlap gives a better orthomosaic, at the cost of more lines and photos.'],
          ['Speed', 'Faster finishes sooner; too fast blurs photos in low light.'],
        ]} />
        <Note tone="warn">If a route is longer than one battery, a warning tells you the minimum number of drones to use. Never launch past it.</Note>
        <P>
          During the flight, each drone card shows its altitude, speed, satellites, photos, battery and progress.{' '}
          <b>Return home</b> and <b>Land now</b> take over at any time. The <b>Flight log</b> lists the messages from
          every autopilot, warnings in amber.
        </P>
        <Table head={['Status', 'Meaning']} rows={[
          [<span className="pill pill-warn">initialising</span>, 'Waiting for GPS and the position estimate (about 40 s after power-on).'],
          [<span className="pill pill-green">ready</span>, 'Can be sent on a mission.'],
          [<span className="pill pill-danger">pre-arm failed</span>, 'The autopilot refuses to arm; the reason is shown on the card.'],
          [<span className="pill pill-green">surveying</span>, 'Flying its lines and taking photos.'],
          [<span className="pill pill-warn">returning</span>, 'Coming home, at the end or after a failsafe.'],
          [<span className="pill pill-danger">offline</span>, 'No link with the drone.'],
        ]} />
      </>
    ),
  },
  {
    id: 'sim', title: 'Simulation lab', icon: 'drone', roles: FLEET,
    body: (
      <>
        <P>
          Simulated drones run the real ArduPilot firmware with a physics model. Everything you rehearse here
          (missions, failsafes, the timing of a survey) behaves as it will on a real drone.
        </P>
        <Steps items={[
          <>In Fleet, tab <b>Simulation</b>, pick a field and click <b>Spawn at this field</b>. The drones appear next to it and become ready after about 40 s. Choose 2× or 5× to speed up time.</>,
          <>Launch a survey from the <b>Mission</b> tab as usual.</>,
          <>Back in <b>Simulation</b>, under <b>Scenario</b>, inject a problem into all simulated drones or the ones you pick. Watch the drone's reaction on the map and in the flight log.</>,
          <><b>Reset all</b> clears every fault. <b>Clear</b> removes the simulated drones.</>,
        ]} />
        <Table head={['Scenario', 'What the drone does']} rows={[
          ['Wind and gusts', 'Drifts and works harder: slower lines, faster battery drain.'],
          ['GPS lost', 'The position estimate fails: the drone lands where it is.'],
          ['GPS weak', 'Few satellites: the position wanders, and arming may be refused.'],
          ['Radio link lost', 'Radio failsafe: returns home and lands.'],
          ['Battery low', 'Low-battery failsafe: returns home and lands.'],
          ['Battery critical', 'Critical-battery failsafe: lands immediately, wherever it is.'],
          ['Compass failed', 'Arming is refused. In flight, watch for compass and EKF warnings.'],
          ['Motor failure', 'One motor stops. A quadcopter cannot stay up: it crashes.'],
        ]} />
        <Note>Faults can only reach simulated drones. The server and the fleet service both refuse them for real aircraft.</Note>
        <P><b>Suggested drills:</b> a full survey with 4 drones; radio loss mid-survey; low battery far from home; strong wind (10 m/s) across the lines.</P>
      </>
    ),
  },
  {
    id: 'real', title: 'Connecting a real drone', icon: 'gps', roles: ['operator', 'super_admin'],
    body: (
      <>
        <P>Any drone running ArduPilot (or another MAVLink autopilot) works. The fleet service connects to it with one setting:</P>
        <Table head={['Link', 'Setting']} rows={[
          ['USB telemetry radio on the laptop', <span className="mono">FLEET_VEHICLES="dz-01=serial:/dev/ttyUSB0:57600"</span>],
          ['4G companion computer', <span className="mono">FLEET_VEHICLES="dz-01=udpin:0.0.0.0:14550"</span>],
          ['Several drones', 'One entry each, separated by commas, each drone with its own SYSID_THISMAV.'],
        ]} />
        <P>Set the camera trigger on the drone (CAM1_TYPE) so photo positions appear on the map.</P>
        <Note tone="warn">Before a real flight: rehearse the same field and settings in the simulation, check the battery warning, confirm the home position, and keep a pilot ready to take over.</Note>
      </>
    ),
  },
  {
    id: 'team', title: 'Team and accounts', icon: 'users', roles: ['super_admin'],
    body: (
      <P>
        In <Link to="/team" className="underline">Team</Link>, <b>Add person</b> creates an agronomist or a flight
        operator with a temporary password. Farmers are created by their agronomist, never here. Filter the list
        by role with the buttons above it.
      </P>
    ),
  },
  {
    id: 'keys', title: 'Shortcuts and terms', icon: 'menu', roles: ALL,
    body: (
      <>
        <Table head={['Key', 'Action']} rows={[
          [<><K>Ctrl</K><K>K</K></>, 'Command palette: go to a page, switch theme, log out.'],
          [<K>O</K>, 'Overview'], [<K>P</K>, 'Projects'], [<K>F</K>, 'Fleet'], [<K>R</K>, 'Reports'],
          [<K>U</K>, 'Team (admins)'], [<K>G</K>, 'This guide'], [<K>T</K>, 'Light / dark theme'],
          [<K>Esc</K>, 'Close a panel or the palette'],
        ]} />
        <Table head={['Term', 'Meaning']} rows={[
          ['Orthomosaic', 'One map made by stitching all the photos of a flight.'],
          ['Resolution (GSD)', 'Ground size of one pixel, in cm. Smaller is sharper.'],
          ['Overlap', 'How much neighbouring photos cover the same ground.'],
          ['Failsafe', "The autopilot's automatic reaction to a problem: return home or land."],
          ['Pre-arm checks', 'Safety checks the autopilot runs before it lets the motors start.'],
          ['EKF', 'The autopilot\'s position and attitude estimator.'],
        ]} />
      </>
    ),
  },
]

export default function Guide() {
  const { user } = useAuth()
  const sections = useMemo(() => SECTIONS.filter((s) => user && s.roles.includes(user.role)), [user])
  const [active, setActive] = useState(sections[0]?.id)

  // Highlight the section in view.
  useEffect(() => {
    const els = sections.map((s) => document.getElementById(s.id)).filter(Boolean) as HTMLElement[]
    const io = new IntersectionObserver(
      (entries) => {
        const top = entries.filter((e) => e.isIntersecting).sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top)[0]
        if (top) setActive(top.target.id)
      },
      { rootMargin: '0px 0px -70% 0px' },
    )
    els.forEach((el) => io.observe(el))
    return () => io.disconnect()
  }, [sections])

  return (
    <div className="grid items-start gap-5 lg:grid-cols-[220px_minmax(0,1fr)]">
      <nav className="sticky top-0 hidden lg:block" aria-label="Guide contents">
        <p className="eyebrow mb-2">Contents</p>
        <ol className="space-y-0.5">
          {sections.map((s, i) => (
            <li key={s.id}>
              <a href={`#${s.id}`}
                onClick={(e) => {
                  e.preventDefault()
                  document.getElementById(s.id)?.scrollIntoView({ behavior: 'smooth', block: 'start' })
                }}
                className="flex items-center gap-2 px-2 py-1 text-[12.5px]"
                style={active === s.id
                  ? { background: 'var(--select-dim)', color: 'var(--on-select-dim)', borderRadius: 2 }
                  : { color: 'var(--muted)' }}>
                <span className="num w-4 text-right" style={{ opacity: 0.7 }}>{i + 1}.</span> {s.title}
              </a>
            </li>
          ))}
        </ol>
      </nav>

      <article className="panel max-w-3xl px-8 py-7 text-[13.5px]">
        <p className="eyebrow mb-1">Guide{user ? ` · for ${ROLE_LABEL[user.role].toLowerCase()}s` : ''}</p>
        <h1 className="mb-1 text-[20px] font-semibold">How Aircrop works</h1>
        <p className="mb-6 text-[12.5px]" style={{ color: 'var(--muted)' }}>
          Only the parts you can use are shown. {sections.length} sections.
        </p>
        {sections.map((s, i) => (
          <section key={s.id} id={s.id} className="scroll-mt-4 pt-5" style={i ? { borderTop: '1px solid var(--border)' } : undefined}>
            <h2 className="mb-3 flex items-center gap-2 text-[15px] font-semibold">
              <span className="num" style={{ color: 'var(--faint)' }}>{i + 1}.</span>
              <Icon name={s.icon} size={15} style={{ color: 'var(--muted)' }} /> {s.title}
            </h2>
            {s.body}
          </section>
        ))}
      </article>
    </div>
  )
}
