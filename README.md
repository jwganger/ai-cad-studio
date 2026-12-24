# AI CAD Studio

AI CAD Studio is an AI-centered CAD studio for parametric 3D design and print preparation. It combines a Fusion-style manual CAD editor in the browser with AI-assisted workflows that turn photos, video, and measurements of a physical object into editable 3D models, for example holders, hangers, and case inserts for power tools. It is designed to run on a Windows PC.

This is a portfolio copy of the source code. Product design files, design libraries, project databases, and credentials are not included (see [Privacy](#privacy)).

## Screenshots

All screenshots are real captures of Studio running locally on a fresh, empty database. The model shown is a simple sample block with a hole, drawn in the editor for the screenshot. It is not a product design.

![Studio home page](docs/screenshots/01-home.png)

*Home: start a new project, capture a part, reuse a saved recording, adapt an existing design, and see saved work and AI usage for the month.*

![Sketching a rectangle and circle](docs/screenshots/02-sketch.png)

*The manual CAD editor in sketch mode: a rectangle and a circle drawn on the XY plane, with the sketch grid and the Create Sketch panel.*

![Extrude preview](docs/screenshots/03-extrude-preview.png)

*Extruding the sketch: a live preview of the solid with the extrusion depth (20 mm) and direction controls.*

![Finished solid](docs/screenshots/04-model.png)

*The finished solid in the editor, with the browser tree, ViewCube, design history, and export, print preview, and support painting tools.*

## Features

**Manual CAD editor (Tool Studio)**
- A browser-based 3D editor with a Fusion-style layout: browser tree, ribbon tabs (Design, Solid, Assemble, References, Review), ViewCube, and design history.
- Sketching with lines, rectangles, circles, arcs, polygons, snaps, and dimensions, including dimension expressions and parameters.
- Solid features such as extrude, revolve, loft, text, fillet and chamfer (including variable and tangent-chain fillets), move/copy, mirror, pattern, combine, and construction planes.
- Face and edge selection, measurement tools, and design checks.
- Import of STEP and STL files, and export of editable STEP and STL files.

**Tool and accessory workflows**
- Tool projects collect reference photos, video, drawings, and CAD files for an exact tool model, then build and correct a shape before measurements are applied. Scaling from confirmed measurements is the last step.
- AI review compares rendered model views with reference photos and proposes corrections. Results stay proposals until a person keeps or rejects them.
- Holder and insert tools adapt an existing design to a tool, with clearance checks and protected areas.
- Saved tools go into a tool library that accessory designs can reuse.

**Capture, measurement, and video**
- Phone capture of photos and video, with spoken or typed caliper readings stored as measurement evidence.
- Video-to-design proposes a shape from a recording, scaled by a few measured spans.
- Conflicting measurements block CAD work until they are resolved.

**Inserts and release**
- Saves a container's usable interior and tool envelopes, lays out inserts, and prepares printable test pieces.
- Tracks physical test results before a version can be promoted.

**Slicing and print preview**
- A slicer script drives Bambu Studio from the command line with a saved printer profile, including painted support marks.
- Print preview inside the editor shows sliced layers.

**Safety and cost controls**
- Design history is stored as immutable revisions in a local SQLite database with a hash-checked asset store.
- AI calls go through a monthly spending limit with reservations and usage tracking.
- Nothing is sent to a printer automatically.

## Architecture

| Path | Contents |
| --- | --- |
| `outputs/tool-studio/` | CAD engine, Tool Studio editor (`web/`), operator commands, and design checks |
| `outputs/tool-studio/qa/` | Regression tests and file verification scripts |
| `outputs/phase3/` | Local service (`app.py`), startup script (`start.ps1`), capture, AI provider, budget, and phone access |
| `outputs/phase3/cloud/` | Optional hosted phone entry point (Next.js on Vercel) that relays to the home PC |
| `outputs/phase0/` to `outputs/phase5/` | Earlier build phases that the current service still imports |
| `outputs/device-master/` | Device reference and photo profile tools |
| `studio-slicer/` | Slicing script, printer profile, and painted support handling |
| `work/` | Copies of the saved CAD regression tests, two small test fixtures, and the isolated test server scripts. Studio creates its Python environment and database here. |
| `docs/screenshots/` | Screenshots used in this README |

- **Stack:** Python with CadQuery and Open CASCADE for geometry, SQLite for the project store, plain JavaScript with three.js for the editor, and Next.js for the optional hosted phone page.
- **Runs on:** Windows. The local service listens on `http://127.0.0.1:8767`. Some parts use Windows-only features such as DPAPI for stored keys and Bambu Studio for slicing.

## Local demonstration

Use a fresh Windows 11 x64 checkout with Python 3.12, Node 24, npm and Git. Install Chrome for browser regressions. Keep any working installation separate. Review the [Pillow advisory](SECURITY.md) before accepting inputs. From PowerShell at the repository root run

~~~powershell
py -3.12 -m venv work\.venv
$python = ".\work\.venv\Scripts\python.exe"
& $python -m pip install --only-binary=:all: -r requirements-dev.txt
npm.cmd ci --ignore-scripts --prefix outputs/phase2
npm.cmd ci --ignore-scripts --prefix outputs/tool-studio/qa
npm.cmd --prefix outputs/phase2 run build
$env:DESIGN_PORT = "8878"
$env:DESIGN_DISABLE_DAILY = "1"
$env:DESIGN_DATA = "$PWD\work\demo"
$env:DESIGN_LAN_IP = ""
& $python outputs/phase3/app.py
~~~

Open [the editor](http://127.0.0.1:8878/tool). Create a fictional manual project. Sketch a rectangle on XY, extrude it, select a face and cut a circle through it. Compare preview and saved history, reject a change and reopen the project. Stop with Ctrl+C. No account, relay, hardware or paid call is needed. The [health endpoint](http://127.0.0.1:8878/api/health) checks the database and CAD kernel.

Use requirements.txt for the desktop dependencies alone. Phase 0 files record the historical environment. The [engineering guide](docs/ENGINEERING.md) covers optional services, recovery and QA. The original launcher also starts credential setup and configured workers. Use the direct command above for demonstrations.

## How it was built

The system was designed around a practical workflow: how manual CAD, reference capture, measurements, and accessory design should fit together. The code and documentation were written with Codex, an AI coding assistant, from those design decisions, and later changes came from problems found during real design work.

## Testing

After stopping the demo, run these checks in the same PowerShell session.

~~~powershell
.\quality.ps1 -Python $python
& $python verify.py
& $python verify.py --browser
~~~

The demo disables daily maintenance, including automatic checks for a fixed Pillow release. See [image safeguards and patch review](SECURITY.md#image-handling-and-patch-review) for network behavior and the outstanding dependency finding.

The runner uses disposable workspaces and lists tests needing private fixtures. Keep port 8879 available. See the [local assessment](docs/ASSESSMENT.md), [manufacturing summary](docs/EXECUTIVE.md), [change history](CHANGELOG.md) and [review process](CONTRIBUTING.md).

## Privacy

Example people, operators, customers, contact information and ownership records are fictional. Demonstration geometry, measurements, relationships and units are intentional regression inputs. Credentials are handled separately.

- This is a portfolio copy, not a live installation. It contains no project database, design library, product design files (STEP, STL, F3D, 3MF), product photos, or generated job output.
- Credentials, API keys, environment files, and stored sign-in state are not included.
- The Windows user name in file paths was replaced with `<user>`, and the home-network address was replaced with `<LAN-IP>`.
- Internal Codex working notes, old backup copies of source files, and one-off development, design, and review scripts in `work/` were removed.
- The screenshots come from a local copy running on a fresh, empty database, with a sample block drawn in the editor.

## License

No license is included. All rights are reserved by the owner unless a license is added.
