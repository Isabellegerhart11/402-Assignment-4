# Collapse the decision log

## User request

Make the paper-automation decision log a collapsible section. Explain what the
`SKIPPED` indicator means and whether it indicates a malfunction.

## Implemented behavior

- The decision log is collapsed by default.
- Its summary displays the number of reviewed runs and a Show/Hide affordance.
- Expanding it preserves every decision trace and its discussion action.
- A persistent note explains that a skipped result is a safe outcome: the
  review completed, but a safeguard intentionally created no simulated order.
- The skipped badge includes the same explanation as a tooltip.

