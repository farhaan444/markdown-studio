# Dark scan line

The chosen look. `dark-scan-line.png` shows a file being converted.

| Use | Colour |
| --- | --- |
| Page background | `#03303C` |
| Stage | `#0B5C68` |
| Paper and main text | `#F1FFFB` |
| Scanned part of the paper | `#062C36` |
| Scan line and main button (text `#1D0600`) | `#FF5A3C` |
| Upload icon | `#FF7A5F` |
| Current file, Markdown marks | `#FFD84D` |
| Success | `#7CF5D6` |
| Failure text | `#FFB3A3` |
| Waiting text | `#A9CFCB` |
| Body text on the stage | `#C5E4DF` |
| Dashed drop border | `#5FB4B8` |
| Dividers | `#1C5864` |
| Small buttons | `#12505C` |

- Font: Familjen Grotesk 400 to 700, bundled with the app. Markdown characters use `ui-monospace, Consolas`.
- Radii: stage 28px, drop area 18px, buttons 14 to 16px, paper 18px.
- Buttons shrink to 0.97 when pressed, 140ms, `cubic-bezier(0.23,1,0.32,1)`.
- Two columns (stage, file list) that stack on narrow windows.
- Scan animation on a canvas: the paper rises in; an 8px coral line with a glow and a percentage moves down as
  the progress bar, with small marks drifting above it; at 100% scattered characters settle into Markdown and the
  paper lifts away.
- Each row has a file-type icon in its own colour. The results show a mint tick and "Completed".
- A file with no text shows "No text found" and "Moving on to the next file".
- Reduced motion: show one still frame, no movement.
