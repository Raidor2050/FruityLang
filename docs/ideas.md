# Ideas (out of scope for v1)

Revisit when Image-Line's API grows. Ops are designed so new functions slot into Lane A.

- Place, move and list playlist clips (currently Lane C drag-out).
- Load VST plugins; load samples straight into channels.
- Set pattern length directly (no setter as of stubs 37.0.1).
- Native tempo setter (the manual lists one at API 38; switch from the `REC_Tempo` fallback once it
  appears in the stubs).
- Read marker positions (today we remember the ticks of markers we created).
- Audio rendering/mixdown automation, stem separation.
- Mobile app, cloud sync, multi-user collaboration.
