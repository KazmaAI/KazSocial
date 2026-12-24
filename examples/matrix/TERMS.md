# Matrix: terms and data duties (read 24 December 2026)

- matrix.org homeserver terms, effective 14 August 2025:
  https://matrix.org/legal/terms-and-conditions/
  - 7.1: no "unsolicited or bulk communications". Floor `matrix.floor.after_they_wrote`.
  - 7.1: no use that overburdens or impairs the service. Polling every 60 s;
    `Retry-After` is honoured.
  - 2.1: users are 18 or older with a verified email (the organisation's duty).
  - 3.2: unencrypted messages and media may be scanned by the homeserver.
- Matrix.org Code of Conduct 2.0.0: no continued one-to-one contact after a
  request to stop (the core's opt-out words).
  https://matrix.org/legal/code-of-conduct/
- Specification: `m.notice` is for automated clients and never triggers an
  automatic reply; this module sends `m.notice` and ignores incoming ones.
- Data: a redaction erases the stored words. A deactivated account is not
  reported by the API; leaving a room is all this module can see.

The terms of an organisation's own homeserver were not read.
