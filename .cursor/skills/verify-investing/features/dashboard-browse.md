# Dashboard browse

Dashboard browse lets a user open the generated 捡垃圾研究台 page, see the default 捡垃圾 tab, and confirm the page rendered with market data rather than an empty shell.

## Sub-features

- `browse-serve` serves `outputs/index.html` on localhost.
- `browse-title` shows the heading `捡垃圾研究台`.
- `browse-tabs` shows market buttons and research tabs such as `捡垃圾`.
- `browse-shot` captures a screenshot of the served page.

## How to get to it (user POV)

- Build the dashboard.
- Open `outputs/index.html` in a browser.
- The default tab is 捡垃圾. Market filters include 三地合计, 美股, 港股, and A 股.

## Driving it with control-investing

Preconditions:

- `outputs/index.html` exists.
- `google-chrome` is installed.

- **Serve.** Run `python3 .cursor/skills/verify-investing/control-investing serve`. The printed URL returns the dashboard.
- **Dump DOM.** Run `python3 .cursor/skills/verify-investing/control-investing dump-dom`. The saved HTML contains `捡垃圾研究台` and `捡垃圾`.
- **Screenshot.** Run `python3 .cursor/skills/verify-investing/control-investing screenshot`. The PNG exists and is non-empty.
- **Stop.** Run `python3 .cursor/skills/verify-investing/control-investing cleanup`. Evidence files remain.

## Gotchas

- Opening the HTML as a `file://` URL can work, but the skill serves HTTP so the proof matches a normal local open.
- A screenshot of a missing dashboard is not proof. Build first.
- The page is a generated snapshot. Quote dates come from the last successful build.
- Search, row selection, and CSV export are in-page JavaScript. If a task changes those controls, extend this recipe and capture the resulting DOM, not only the first paint.
