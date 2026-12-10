"""Privacy: retention, legal holds, data subject requests, consent, the record of processing,
residency, breaches, offboarding and the law profiles.

Erasure has one path: every area that keeps personal data offers an
:class:`~kazmax.ports.privacy.ErasurePort`, and a request, a retention rule, an X compliance result or an
offboarding reaches every copy through it, after the forget ledger records it.
"""

from __future__ import annotations
