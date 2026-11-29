# 70 second demo script

One number changes in `params.yaml`. The CAD, the CFD and the firmware header follow it, then CI blocks a bad pull request.

A finished take of this script was recorded from the real Studio. Use it as a reference, or record your own with the steps below. Timings were measured on a 12 thread laptop with Intel integrated graphics.

## Before you record

```console
python docs/demo/prepare_demo.py
```

This takes about 2 minutes. It resets the workspace to `~/paramfabric-demo`, creates the bad pull request, runs a timed rehearsal, imports the wing, builds the wing lengths the script uses ahead of time and opens the Studio in its own window at 125% zoom.

Leave it running, then:

1. Open `params.yaml` and `config.h` from the workspace in VS Code, side by side, next to the Studio. VS Code reloads changed files by itself, Notepad doesn't.
2. Open Windows Terminal in the workspace at about 20 pt, and paste the PATH line that `prepare_demo.py` printed.
3. Open a WSL window and leave it open. It stops WSL going to sleep, which adds seconds to the first solve.
4. Set up three OBS scenes at 1920x1080: **Studio**, **Studio + VS Code**, and **Terminal**.
5. Turn off notifications.

Live sync checks `params.yaml` every 2.5 s, so the wing changes within a few seconds of saving. Save with Ctrl+S, and change only the number.

## The script

About 110 words in short sentences, with soft music underneath and no subtitles. Times are the finished video, not the raw take.

### 0:00 to 0:16: change one number

| Time | On screen | Voiceover |
|---|---|---|
| 0:00 | **Studio** scene. The wing at 600 mm. Orbit slowly with the mouse. | "This is a drone wing. Real CAD. One parameter file drives it." |
| 0:06 | **Studio + VS Code** scene. In `params.yaml`, change `wing_length` from `600` to `800`. Save. | "Let's make it longer. Six hundred millimetres... to eight hundred. Save." |
| 0:11 | The wing grows. The Studio shows *Applied from params.yaml*, then *Wrote 1 constant to source: config.h*, and `WING_SPAN_MM` becomes `1600` in VS Code. | "The model rebuilds. And the firmware header updates itself." |

### 0:16 to 0:35: mesh, solve, look inside

| Time | On screen | Voiceover |
|---|---|---|
| 0:16 | **Studio** scene. Click **Run Simulation**. | "Now, one click. It meshes the wing. OpenFOAM solves it." |
| 0:18 | **Cut in editing**: squeeze the wait into 3 s with a label giving the real time, such as *Sped up. This run took 40 s*. | |
| 0:23 | Results appear. Hold on the numbers on the right. | "A first look, in under a minute." |
| 0:27 | Click **Vectors** to turn the arrows off. Streamlines are left. | "Here's the airflow." |
| 0:30 | Click **Cut**, then **Y**. Drag the plane slider slowly along the span. | "And a slice, anywhere along the span." |

### 0:35 to 0:44: once more

| Time | On screen | Voiceover |
|---|---|---|
| 0:35 | Turn off **Cut**, **Contour** and **Streamlines**, so the wing shows rather than the old result. **Studio + VS Code** scene. | |
| 0:37 | In `params.yaml`, change `800` to `900`. Save. The wing grows, and `WING_SPAN_MM` becomes `1800`. | "Once more. Nine hundred. Save. Everything follows." |

### 0:44 to 1:10: CI catches the mistake

| Time | On screen | Voiceover |
|---|---|---|
| 0:45 | **Terminal** scene. Run `git diff main pr/wing-area-units -- params.yaml`. Wing area goes from `m**2` to `m`. | "Now a teammate opens a pull request. One unit changed. Square metres, to metres. Easy to miss." |
| 0:53 | Run `paramfabric ci-check --base main --head pr/wing-area-units --approvals off --drift off`. It takes about 6 s, trim the wait. | "Paramfabric checks every pull request." |
| 0:57 | The report: **Paramfabric gate failed**. Zoom to the `unit-mismatch` row. | "Blocked. An area can't be a length." |
| 1:03 | End card: Paramfabric, your link. | "Paramfabric. One source of truth, for hardware teams." |

## If something goes wrong

- **The wing doesn't change after a save.** Check the Studio's status bar says *Code sync ... live*, and that you edited `params.yaml` in the workspace, not the one in `docs/demo/demo_workspace`. If the file can't be read or a unit doesn't add up, the Studio says so in a message and keeps the old value.
- **The solve takes much longer than 40 s.** Close Chrome tabs and other heavy programs. The label in the cut has to give your real time.
- **The rehearsal says the result isn't reliable.** Don't record it. Run `prepare_demo.py` again, and if it repeats, something changed in the wing or the settings.
- **To start over,** press Ctrl+C in the `prepare_demo.py` window and run it again.

## What's real, and what to be careful saying

Nothing here is mocked, but a sharp viewer may ask about these:

- **The morph is built ahead of time.** A first rebuild at a new length takes about 4 s and a repeat about 0.2 s. `prepare_demo.py` builds 800 and 900 in advance, so don't claim the rebuild is instant.
- **The solve is sped up, and the video says so.** 33 to 44 s in testing. The reference take's label gives its own real time, which is longer because recording the screen slows the solver down.
- **The CFD is a coarse preview.** 27,172 tetrahedra with no prism layers, and 60 iterations. The Studio rates it reliable because forces settled to within 0.25%, and drag at 60 iterations (0.685 N) is within 0.3% of 300 iterations (0.683 N). That's stability, not accuracy. It hasn't been compared with a wind tunnel or a finer mesh, so don't quote it as the wing's real drag.
- **Don't quote the 0.16 drag coefficient.** It uses the frontal area of the bounding box, as the panel says. On wing area it's about 0.025.
- **The header is parsed, not compiled.** Python goes through an AST, but C and C++ headers use a pattern-based parser. Say "parses", not "AST".
- **The match is by name.** `WING_SPAN_MM` updates because a parameter is called `wing_span_mm`.
- **`--approvals off --drift off` are there for the demo.** They keep this one error as the only one on screen.
- **In the reference take,** the editor and terminal panels show the real files and the real command output, captured while recording. The ci-check wait was trimmed and its Markdown formatting tidied for the screen, with the words unchanged.

## Using a different wing

`python docs/demo/make_wing.py` regenerates the STEP file. Keep the surfaces smooth. Straight segments used to make the mesher hang. That's fixed now, but the thin strips still give poor cells and a CFD run that can diverge.
