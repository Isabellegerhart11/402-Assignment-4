# Remove assistant and indicator panel clutter

## User request

Remove the following visible text from the chart workstation:

- the live session identifier;
- the connected/microphone status sentence;
- “OpenAI live · read-only”;
- the typed-chat grounding summary;
- “Read-only · workstation grounded”;
- the selected indicator-type description.

## Implementation boundary

Only the selected presentation text is removed. The voice session identifier,
voice connection state, and typed-chat grounding context remain available to
the application logic. The microphone badge, Start/End controls, transcripts,
provider errors, chart data, and indicator configuration behavior remain
unchanged.

## Verification plan

- Build the production Vue bundle.
- Run the isolated browser SmokeTest.
- Continue checking that typed answers use current market/account facts and do
  not mutate the simulated account, without depending on the removed grounding
  caption.
