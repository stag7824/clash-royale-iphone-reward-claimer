# Clash Royale iPhone Reward Claimer

A local macOS script that claims free Clash Royale rewards through Apple's iPhone Mirroring. It matches small regions of the mirrored game window against saved color patterns and taps recognized controls. It runs without an AI service or an API key.

## Run

Open Clash Royale in iPhone Mirroring and navigate to Pass Royale or a supported reward screen. Keep the mirror visible and unobstructed. You can use any portrait window size. The claimer scales its English reward patterns and tap locations to the game area, accounting for the Mac toolbar and border.

On a Mac with Python 3 and PyObjC installed, run these commands from the repository directory. The first command previews the recognized control. The second starts claiming.

```sh
python3 claim-rewards.py --check
python3 claim-rewards.py
```

If Python reports that Quartz or AppKit is missing, install the dependencies in a virtual environment.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python claim-rewards.py --check
.venv/bin/python claim-rewards.py
```

macOS may request Screen & System Audio Recording and Accessibility for your terminal. Reopen the terminal after changing its permissions. To stop the script, return to the terminal and press Control-C.

If a window covers a reward, the script pauses and reports which app is at the tap location when macOS can identify it. Bring iPhone Mirroring forward or move the covering window aside. The script checks the game screen again and resumes automatically.

## Reward handling

The profile recognizes the previous-season claim list, the queued Pass Royale rewards control, free Pass tiers, Lucky Loop and chest reveals. When the floating queue tile covers a green Free Pass Claim button, it skips that covered target and selects another visible claim. It taps the queue control once per run and scans the lane in both directions when no claim is visible. It stops if the same Claim button remains after a tap. When the game offers gold for an incoming reward that exceeds the inventory cap, the script accepts the conversion. The script stops on an unfamiliar screen and reports tap counts. Multiple taps can be required to reveal one reward.

The matching data lives in `reward-screens.json`. The screenshot matching and tap coordinates scale with the iPhone Mirroring window, including windows with different proportions. The current profile recognizes the queued Pass Royale rewards button shown when rewards are waiting. Game updates and UI language can change what the profile recognizes. Use `--check` to see which action a screen matches. The Python script runs independently. The JavaScript adapter is for sessions with Codex Computer Use.

## License

MIT. This is an independent fan project.
