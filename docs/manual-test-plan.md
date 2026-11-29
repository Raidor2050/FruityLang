# Manual test plan (real FL Studio 21)

Steps that FakeFL can't cover. Fill in the Result column with your FL build and the date.
Later milestones add steps.

## 0 · Ground-truth checks (open questions from M0)

| # | Step | Expected | Result |
|---|---|---|---|
| 0.1 | In FL 21.2.x, open View ▸ Script output. In a device script's `OnInit`, print `general.getVersion()` and `ui.getVersion()` | Prints the API number and the FL version. Record both here and in `docs/fl-api-matrix.md` | |
| 0.2 | In the same script, try `import json` and print OK or missing | Records whether `json` ships with FL's interpreter | |
| 0.3 | Print `sys.version` | Confirms the embedded Python version (expected ≈3.9) | |
| 0.4 | Call `patterns.findFirstNextEmptyPat(midi.FFNEP_FindFirst \| midi.FFNEP_DontPromptName)` | Selects or creates an empty pattern with no name prompt | |
| 0.5 | Call `general.processRECEvent(midi.REC_Tempo, 142000, midi.REC_Control \| midi.REC_UpdateControl)` | Tempo shows 142.000 | |
| 0.6 | In the piano roll, run a script from Scripts that calls `flpianoroll.score.addNote` | One note appears, and Ctrl+Z removes it | |
| 0.7 | Call `mixer.setTrackVolume(1, 0.8)`, then print `mixer.getTrackVolume(1, 1)` | Prints about 0.0 (dB). Confirms the readback used by decision D3 | |
