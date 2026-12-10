# Refresh the workstation UI

## User request

> I want to change the UI. Make the font Roboto. The color palette will consist
> of an ivory background with very light baby blue accents. For bolder lettering
> like the headings, a navy blue will be used. Remove any unnecessary wording or
> clutter from the UI.

## Implemented direction

- Use Roboto as the primary UI typeface, with safe local fallbacks while the
  hosted font loads.
- Apply one shared palette: ivory page and card surfaces, very-light baby-blue
  accents and borders, and navy headings and primary controls.
- Retain green/red only where direction or state has assignment meaning, such
  as rising/falling candles and explicit success/error feedback.
- Restyle the chart canvas, inspector, tables, forms, typed assistant, voice
  assistant, automation, backtest, and navigation as one visual system.
- Remove redundant eyebrow labels, repeated validation success messages, and
  long helper paragraphs. Preserve data source, live/replay state, simulated
  trading boundaries, safeguards, calculations, and evidence needed for the
  assignment demonstration.

## Verification plan

- Build the production Vue bundle.
- Run the full isolated workstation SmokeTest.
- Assert the computed body font, ivory background, and navy heading color.
- Save and inspect a full-page browser screenshot while retaining the existing
  functional, accounting, AI-safety, and SQLite-integrity checks.
