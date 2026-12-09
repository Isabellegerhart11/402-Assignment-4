# Use live Yahoo data exclusively

Configure the normal Assignment 4 runtime so the chart, indicators, decisions,
and streamed updates use only observations received from the Yahoo Finance
WebSocket. Recorded fixtures may remain available only inside explicit replay,
recorded-test, and disposable SmokeTest workflows; they must never leak into
the normal Yahoo chart.

Preserve the existing OpenAI agents, read-only voice assistant, simulated paper
account, and verification tooling. Do not store or expose credentials.
