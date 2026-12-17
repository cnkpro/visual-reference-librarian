# 5-line brief

Confirm this with the user before starting a long library build. Propose sensible defaults if the user says to just start.

```text
1. Use case & medium:        <e.g. branding / motion / UI-UX / games / print / 3D / illustration>
2. Facets & target depth:    <4–6 facets>; target <100–300+> items total, ~<25–50> per facet, in batches of 25–40
3. Usability & resolution:   floor 1000 px long side (800 px for vertical graphics/logos/icons); flagged archival exceptions < 10% per facet
4. Sources & media types:    <primary archives: Internet Archive scans, museum open access, design archives, sleeves, video frame-grabs>; images / video stills / PDFs
5. Storage & exclusions:     </workspace/reference-libraries/<topic-slug>/ on the bot's computer, or the user's configured local folder>; exclude <era / style / AI-generated images>
```

## Example (filled in)

```text
1. Use case & medium:        Motion-graphics title sequences; reference for a short film opener
2. Facets & target depth:    Typography, color & texture, layout & grids, transitions, title cards, graphic motifs; ~180 items, ~30 per facet
3. Usability & resolution:   1000 px long side; 800 px for logos/wordmarks; archival exceptions flagged
4. Sources & media types:    Film archive stills, museum/design archive scans, yt-dlp + ffmpeg frame-grabs from official uploads
5. Storage & exclusions:     /workspace/reference-libraries/title-sequence-design/; exclude AI-generated images and anything after 1999
```
