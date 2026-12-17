# 5-line brief

Send this to the user before starting a long library build, then **pause and wait for their confirmation**. Start without waiting only if the user explicitly says to start immediately ("just start" / "don't wait") or already provided all five answers. Propose sensible defaults for anything left open.

## Scope guidance (line 2)

- **Broad domain / designscape** (era, genre, UI pattern, aesthetic): 4–6 facets; target **100–300+ verified items**, ~25–50 per facet, built in per-facet batches of 25–40.
- **Single object / 3D subject / landmark**: coverage facets (full-body angles, sculptural/close-up details, surface/material/patina, archival/conservation, environment/scale); target **30–60+ high-res views** covering every distinct angle, plus an angle-coverage matrix that shows any unphotographed sides.
- Only build a 20–30 item sampler if the user explicitly asks for a quick pilot.

```text
1. Use case & medium:        <e.g. branding / motion / UI-UX / games / print / 3D / illustration>
2. Scope type, facets & target depth:
                             <broad domain: 4–6 facets, 100–300+ items, batches of 25–40>
                             <single object / 3D: 30–60+ views across every angle + angle-coverage matrix>
3. Usability & resolution:   floor 1000 px long side (800 px for vertical graphics/logos/icons); flagged archival exceptions < 10%
4. Sources & media types:    <primary archives: Internet Archive scans, museum open access, design archives, sleeves, video frame-grabs>; images / video stills / PDFs
5. Storage & exclusions:     </workspace/reference-libraries/<topic-slug>/ on the bot's computer, or ~/reference-libraries/<topic-slug>/ on your preferred host machine>; exclude <era / style / AI-generated images>

Reply "go" to start, or tell me what to change.
```

## Example (filled in, broad domain)

```text
1. Use case & medium:        Motion-graphics title sequences; reference for a short film opener
2. Scope type, facets & target depth:
                             Broad domain. Typography, color & texture, layout & grids, transitions, title cards, graphic motifs; ~180 items, ~30 per facet
3. Usability & resolution:   1000 px long side; 800 px for logos/wordmarks; archival exceptions flagged
4. Sources & media types:    Film archive stills, museum/design archive scans, yt-dlp + ffmpeg frame-grabs from official uploads
5. Storage & exclusions:     /workspace/reference-libraries/title-sequence-design/; exclude AI-generated images and anything after 1999

Reply "go" to start, or tell me what to change.
```
