# Review handoff — PR #42: PAY-311 Add partial refunds and currency-safe amounts

**Link:** http://localhost:7990/projects/PAY/repos/payments-service/pull-requests/42  
**Repo:** `PAY/payments-service` · **Branches:** `feature/PAY-311-refunds` → `main`  
**Author:** Priya Nair · **State:** OPEN · **Updated:** 2026-12-08T09:00:15+00:00  
**Reviewers:** Wei Ming Tan (unapproved), Arun Kumar (needs_work)  
**Commits:** PR head `c0ffee11223` · target head `7f3e2d1c0b9` · merge base `1a2b3c4d5e6`  
**Generated:** 2026-12-08T10:00:17+00:00 · explanation by `heuristic`

## What the author is trying to do

PAY-311 Add partial refunds and currency-safe amounts — Adds `PaymentService.refund()` so ops can refund part of a charge without the admin console.

- 2 file(s) added: `currency.py`, `test_currency.py`
- 3 file(s) modified: `app.yaml`, `service.py`, `validators.py`
- 1 file(s) deleted: `legacy_export.py`
- 1 file(s) moved/renamed: `getting-started.md`
- New code units: `luhn_ok`, `refund`, `test_jpy_has_no_decimals`, `test_sgd`, `test_unknown_currency`, `to_minor_units`
- Removed code units: `export_csv`

## Merge status

⚠ **Conflicted** — 2 file(s) conflict with `main`. See [Conflicts](#conflicts).
- Merge check: Requires 1 more approval

## Risks to check

- Merge conflicts in 2 file(s) — PR cannot merge cleanly into `main`.
- Merge check: Requires 1 more approval
- Configuration files changed — confirm values per environment.
- Files are deleted — search for remaining references.

## Files changed

7 files · +53 / −17 lines

| File | Change | + | − | Conflict |
|---|---|---:|---:|:---:|
| [`config/app.yaml`](#f-config-app-yaml) | Modified | 2 | 2 | ⚠ |
| [`docs/getting-started.md ← docs/setup.md`](#f-docs-getting-started-md) | Renamed | 2 | 1 |  |
| [`src/payments/currency.py`](#f-src-payments-currency-py) | Added | 12 | 0 |  |
| [`src/payments/legacy_export.py`](#f-src-payments-legacy-export-py) | Deleted | 0 | 8 |  |
| [`src/payments/service.py`](#f-src-payments-service-py) | Modified | 12 | 4 | ⚠ |
| [`src/payments/validators.py`](#f-src-payments-validators-py) | Modified | 9 | 2 |  |
| [`tests/test_currency.py`](#f-tests-test-currency-py) | Added | 16 | 0 |  |

## Commits

- `c0ffee11223` Enable refunds flag, bump gateway timeout — Priya Nair
- `02ffee11223` Convert amounts to minor units; add refund() — Priya Nair
- `01ffee11223` Add Luhn check to card validation — Priya Nair
- `00ffee11223` Remove unused legacy CSV exporter — Priya Nair

## Conflicts

*Target* = current `main`; *PR* = `feature/PAY-311-refunds`; *Base* = their common ancestor.

### ⚠ `config/app.yaml`

1 conflicting region(s): the target branch and this PR changed the same lines differently.

**What to do:** Region 1 (base line 4): `main` now has `timeout_seconds: 60`, the PR wants `timeout_seconds: 45`. The author must rebase/merge and pick one side or combine both.

**Region 1** — base line 4, target line 4, PR line 4

Base (before both changes):
```yaml
  timeout_seconds: 30
```
Target `main` replaced it with:
```yaml
  timeout_seconds: 60
```
PR wants to replace it with:
```yaml
  timeout_seconds: 45
```

<details><summary>Merged file with conflict markers</summary>

```yaml
service: payments
gateway:
  url: https://gateway.internal
<<<<<<< target branch
  timeout_seconds: 60
||||||| common ancestor
  timeout_seconds: 30
=======
  timeout_seconds: 45
>>>>>>> pull request
features:
  refunds: true
```

</details>

### ⚠ `src/payments/service.py`

1 conflicting region(s): the target branch and this PR changed the same lines differently.

**What to do:** Region 1 (base line 7): `main` now has `MAX_RETRIES = 5  # raised after INC-1042`, the PR wants `MAX_RETRIES = 4`. The author must rebase/merge and pick one side or combine both.

**Region 1** — base line 7, target line 7, PR line 8

Base (before both changes):
```python
MAX_RETRIES = 3
```
Target `main` replaced it with:
```python
MAX_RETRIES = 5  # raised after INC-1042
```
PR wants to replace it with:
```python
MAX_RETRIES = 4
```

<details><summary>Merged file with conflict markers</summary>

```python
import logging

from .currency import to_minor_units
from .validators import validate_card

log = logging.getLogger(__name__)

<<<<<<< target branch
MAX_RETRIES = 5  # raised after INC-1042
||||||| common ancestor
MAX_RETRIES = 3
=======
MAX_RETRIES = 4
>>>>>>> pull request


class PaymentService:
    def __init__(self, gateway):
        self.gateway = gateway

    def charge(self, card, amount, currency="SGD"):
        validate_card(card)
        minor = to_minor_units(amount, currency)
        for attempt in range(MAX_RETRIES):
            try:
                return self.gateway.charge(card, minor, currency)
            except TimeoutError:
                log.warning("charge timeout, attempt %s/%s", attempt + 1, MAX_RETRIES)
        raise RuntimeError("charge failed")

    def refund(self, charge_id, amount, currency="SGD"):
        """Refund part or all of a previous charge."""
        if amount <= 0:
            raise ValueError("refund amount must be positive")
        return self.gateway.refund(charge_id, to_minor_units(amount, currency), currency)
```

</details>

## File-by-file

<a id="f-config-app-yaml"></a>
### Modified: `config/app.yaml`

**Explanation:** +2 / −2 lines in 2 places. Replaces `timeout_seconds: 30` with `timeout_seconds: 45`. Replaces `refunds: false` with `refunds: true`. ⚠ Conflicts with the target branch.

**Replaced code:**

- Line 4 → 4:

```diff
-   timeout_seconds: 30
+   timeout_seconds: 45
```
- Line 6 → 6:

```diff
-   refunds: false
+   refunds: true
```

<details><summary>Diff</summary>

```diff
--- a/config/app.yaml
+++ b/config/app.yaml
@@ -1,6 +1,6 @@
 service: payments
 gateway:
   url: https://gateway.internal
-  timeout_seconds: 30
+  timeout_seconds: 45
 features:
-  refunds: false
+  refunds: true
```

</details>

<details><summary>Source — File after this PR</summary>

```yaml
service: payments
gateway:
  url: https://gateway.internal
  timeout_seconds: 45
features:
  refunds: true
```

</details>

<a id="f-docs-getting-started-md"></a>
### Renamed: `docs/getting-started.md`

From `docs/setup.md`

**Explanation:** Renamed/moved from `docs/setup.md`. +2 / −1 lines in 2 places. Replaces `# Setup` with `# Getting started`.

**Replaced code:**

- Line 1 → 1:

```diff
- # Setup
+ # Getting started
```

<details><summary>Diff</summary>

```diff
--- a/docs/setup.md
+++ b/docs/getting-started.md
@@ -1,3 +1,4 @@
-# Setup
+# Getting started
 
 Run `make install` then `make run`.
+Refunds are enabled with `features.refunds: true`.
```

</details>

<details><summary>Source — File after this PR</summary>

```markdown
# Getting started

Run `make install` then `make run`.
Refunds are enabled with `features.refunds: true`.
```

</details>

<a id="f-src-payments-currency-py"></a>
### Added: `src/payments/currency.py`

**Explanation:** New file (12 lines). Defines `to_minor_units`.

<details><summary>Diff</summary>

```diff
--- /dev/null
+++ b/src/payments/currency.py
@@ -1,0 +1,12 @@
+from decimal import Decimal, ROUND_HALF_UP
+
+MINOR_UNITS = {"SGD": 2, "USD": 2, "JPY": 0}
+
+
+def to_minor_units(amount, currency):
+    """Convert 12.34 SGD -> 1234 (integer cents) using banker-safe rounding."""
+    exp = MINOR_UNITS.get(currency.upper())
+    if exp is None:
+        raise ValueError(f"unsupported currency {currency}")
+    q = Decimal(str(amount)).quantize(Decimal(1).scaleb(-exp), rounding=ROUND_HALF_UP)
+    return int(q.scaleb(exp))
```

</details>

<details><summary>Source — File after this PR</summary>

```python
from decimal import Decimal, ROUND_HALF_UP

MINOR_UNITS = {"SGD": 2, "USD": 2, "JPY": 0}


def to_minor_units(amount, currency):
    """Convert 12.34 SGD -> 1234 (integer cents) using banker-safe rounding."""
    exp = MINOR_UNITS.get(currency.upper())
    if exp is None:
        raise ValueError(f"unsupported currency {currency}")
    q = Decimal(str(amount)).quantize(Decimal(1).scaleb(-exp), rounding=ROUND_HALF_UP)
    return int(q.scaleb(exp))
```

</details>

<a id="f-src-payments-legacy-export-py"></a>
### Deleted: `src/payments/legacy_export.py`

**Explanation:** Deletes this file (8 lines). It contained `export_csv` — check nothing still calls these.

<details><summary>Diff</summary>

```diff
--- a/src/payments/legacy_export.py
+++ /dev/null
@@ -1,8 +1,0 @@
-import csv
-
-
-def export_csv(rows, path):
-    with open(path, "w") as fh:
-        writer = csv.writer(fh)
-        for row in rows:
-            writer.writerow(row)
```

</details>

<details><summary>Source — Removed file (before)</summary>

```python
import csv


def export_csv(rows, path):
    with open(path, "w") as fh:
        writer = csv.writer(fh)
        for row in rows:
            writer.writerow(row)
```

</details>

<a id="f-src-payments-service-py"></a>
### Modified: `src/payments/service.py`

**Explanation:** +12 / −4 lines in 7 places. Adds `refund`. Edits `charge`. Replaces `MAX_RETRIES = 3` with `MAX_RETRIES = 4`. Replaces `def charge(self, card, amount):` with `def charge(self, card, amount, currency="SGD"):`. Replaces `return self.gateway.charge(card, amount)` with `return self.gateway.charge(card, minor, currency)`. ⚠ Conflicts with the target branch.

**Replaced code:**

- Line 7 → 8:

```diff
- MAX_RETRIES = 3
+ MAX_RETRIES = 4
```
- Line 14 → 15:

```diff
-     def charge(self, card, amount):
+     def charge(self, card, amount, currency="SGD"):
```
- Line 18 → 20:

```diff
-                 return self.gateway.charge(card, amount)
+                 return self.gateway.charge(card, minor, currency)
```
- Line 20 → 22:

```diff
-                 log.warning("charge timeout, attempt %s", attempt)
+                 log.warning("charge timeout, attempt %s/%s", attempt + 1, MAX_RETRIES)
```

<details><summary>Diff</summary>

```diff
--- a/src/payments/service.py
+++ b/src/payments/service.py
@@ -1,21 +1,29 @@
 import logging
 
+from .currency import to_minor_units
 from .validators import validate_card
 
 log = logging.getLogger(__name__)
 
-MAX_RETRIES = 3
+MAX_RETRIES = 4
 
 
 class PaymentService:
     def __init__(self, gateway):
         self.gateway = gateway
 
-    def charge(self, card, amount):
+    def charge(self, card, amount, currency="SGD"):
         validate_card(card)
+        minor = to_minor_units(amount, currency)
         for attempt in range(MAX_RETRIES):
             try:
-                return self.gateway.charge(card, amount)
+                return self.gateway.charge(card, minor, currency)
             except TimeoutError:
-                log.warning("charge timeout, attempt %s", attempt)
+                log.warning("charge timeout, attempt %s/%s", attempt + 1, MAX_RETRIES)
         raise RuntimeError("charge failed")
+
+    def refund(self, charge_id, amount, currency="SGD"):
+        """Refund part or all of a previous charge."""
+        if amount <= 0:
+            raise ValueError("refund amount must be positive")
+        return self.gateway.refund(charge_id, to_minor_units(amount, currency), currency)
```

</details>

<details><summary>Source — File after this PR</summary>

```python
import logging

from .currency import to_minor_units
from .validators import validate_card

log = logging.getLogger(__name__)

MAX_RETRIES = 4


class PaymentService:
    def __init__(self, gateway):
        self.gateway = gateway

    def charge(self, card, amount, currency="SGD"):
        validate_card(card)
        minor = to_minor_units(amount, currency)
        for attempt in range(MAX_RETRIES):
            try:
                return self.gateway.charge(card, minor, currency)
            except TimeoutError:
                log.warning("charge timeout, attempt %s/%s", attempt + 1, MAX_RETRIES)
        raise RuntimeError("charge failed")

    def refund(self, charge_id, amount, currency="SGD"):
        """Refund part or all of a previous charge."""
        if amount <= 0:
            raise ValueError("refund amount must be positive")
        return self.gateway.refund(charge_id, to_minor_units(amount, currency), currency)
```

</details>

<a id="f-src-payments-validators-py"></a>
### Modified: `src/payments/validators.py`

**Explanation:** +9 / −2 lines in 2 places. Adds `luhn_ok`. Edits `validate_card`.

**Replaced code:**

- Line 7 → 13:

```diff
-     if not CARD_RE.match(card["number"]):
-         raise ValueError("bad card number")
+     number = card["number"].replace(" ", "")
+     if not CARD_RE.match(number) or not luhn_ok(number):
+         raise ValueError("invalid card number")
```

<details><summary>Diff</summary>

```diff
--- a/src/payments/validators.py
+++ b/src/payments/validators.py
@@ -1,9 +1,16 @@
 import re
 
 CARD_RE = re.compile(r"^\d{12,19}$")
 
 
+def luhn_ok(number):
+    digits = [int(d) for d in number][::-1]
+    total = sum(digits[0::2]) + sum(sum(divmod(d * 2, 10)) for d in digits[1::2])
+    return total % 10 == 0
+
+
 def validate_card(card):
-    if not CARD_RE.match(card["number"]):
-        raise ValueError("bad card number")
+    number = card["number"].replace(" ", "")
+    if not CARD_RE.match(number) or not luhn_ok(number):
+        raise ValueError("invalid card number")
     return True
```

</details>

<details><summary>Source — File after this PR</summary>

```python
import re

CARD_RE = re.compile(r"^\d{12,19}$")


def luhn_ok(number):
    digits = [int(d) for d in number][::-1]
    total = sum(digits[0::2]) + sum(sum(divmod(d * 2, 10)) for d in digits[1::2])
    return total % 10 == 0


def validate_card(card):
    number = card["number"].replace(" ", "")
    if not CARD_RE.match(number) or not luhn_ok(number):
        raise ValueError("invalid card number")
    return True
```

</details>

<a id="f-tests-test-currency-py"></a>
### Added: `tests/test_currency.py`

**Explanation:** New test file (16 lines). Defines `test_jpy_has_no_decimals`, `test_sgd`, `test_unknown_currency`.

<details><summary>Diff</summary>

```diff
--- /dev/null
+++ b/tests/test_currency.py
@@ -1,0 +1,16 @@
+import pytest
+
+from payments.currency import to_minor_units
+
+
+def test_sgd():
+    assert to_minor_units(12.34, "SGD") == 1234
+
+
+def test_jpy_has_no_decimals():
+    assert to_minor_units(500, "JPY") == 500
+
+
+def test_unknown_currency():
+    with pytest.raises(ValueError):
+        to_minor_units(1, "XXX")
```

</details>

<details><summary>Source — File after this PR</summary>

```python
import pytest

from payments.currency import to_minor_units


def test_sgd():
    assert to_minor_units(12.34, "SGD") == 1234


def test_jpy_has_no_decimals():
    assert to_minor_units(500, "JPY") == 500


def test_unknown_currency():
    with pytest.raises(ValueError):
        to_minor_units(1, "XXX")
```

</details>

## Reviewer checklist

- [ ] Conflicts resolved, and the resolution keeps the target branch's newer intent?
- [ ] Does the change match the PR title/description and linked ticket?
- [ ] Are new code paths covered by tests?
- [ ] Are error cases and edge inputs handled?
- [ ] Nothing still references the removed functions/classes?
- [ ] Config changes are safe for every environment (dev/UAT/prod)?

## Existing PR comments

- **Arun Kumar** (`config/app.yaml`): Why 45s? Ops asked for 60 in INC-1042.

## Appendix — Bitbucket endpoints called

- `200` `/rest/api/latest/projects/PAY/repos/payments-service/pull-requests/42/merge`
- `200` `/rest/api/latest/application-properties`
- `200` `/rest/api/latest/projects/PAY/repos/payments-service/pull-requests/42`
- `200` `/rest/api/latest/projects/PAY/repos/payments-service/pull-requests/42/activities?start=0&limit=100`
- `200` `/rest/api/latest/projects/PAY/repos/payments-service/pull-requests/42/commits?start=0&limit=100`
- `200` `/rest/api/latest/projects/PAY/repos/payments-service/pull-requests/42/changes?withComments=false&start=0&limit=500`
- `200` `/rest/api/latest/projects/PAY/repos/payments-service/pull-requests/42/merge-base`
- `200` `/rest/api/latest/projects/PAY/repos/payments-service/pull-requests/42/diff/docs/getting-started.md?contextLines=5&whitespace=&withComments=false&srcPath=docs%2Fsetup.md`
- `200` `/rest/api/latest/projects/PAY/repos/payments-service/pull-requests/42/diff/src/payments/currency.py?contextLines=5&whitespace=&withComments=false`
- `200` `/rest/api/latest/projects/PAY/repos/payments-service/pull-requests/42/diff/src/payments/validators.py?contextLines=5&whitespace=&withComments=false`
- `200` `/rest/api/latest/projects/PAY/repos/payments-service/pull-requests/42/diff/src/payments/service.py?contextLines=5&whitespace=&withComments=false`
- `200` `/rest/api/latest/projects/PAY/repos/payments-service/pull-requests/42/diff/config/app.yaml?contextLines=5&whitespace=&withComments=false`
- `200` `/rest/api/latest/projects/PAY/repos/payments-service/pull-requests/42/diff/tests/test_currency.py?contextLines=5&whitespace=&withComments=false`
- `200` `/rest/api/latest/projects/PAY/repos/payments-service/pull-requests/42/diff/src/payments/legacy_export.py?contextLines=5&whitespace=&withComments=false`
- `200` `/rest/api/latest/projects/PAY/repos/payments-service/raw/config/app.yaml?at=c0ffee11223344556677889900aabbccddeeff00`
- `200` `/rest/api/latest/projects/PAY/repos/payments-service/raw/docs/getting-started.md?at=c0ffee11223344556677889900aabbccddeeff00`
- `200` `/rest/api/latest/projects/PAY/repos/payments-service/raw/src/payments/service.py?at=c0ffee11223344556677889900aabbccddeeff00`
- `200` `/rest/api/latest/projects/PAY/repos/payments-service/raw/src/payments/currency.py?at=c0ffee11223344556677889900aabbccddeeff00`
- `200` `/rest/api/latest/projects/PAY/repos/payments-service/raw/src/payments/validators.py?at=c0ffee11223344556677889900aabbccddeeff00`
- `200` `/rest/api/latest/projects/PAY/repos/payments-service/raw/src/payments/legacy_export.py?at=1a2b3c4d5e6f708192a3b4c5d6e7f8091a2b3c4d`
- `200` `/rest/api/latest/projects/PAY/repos/payments-service/raw/config/app.yaml?at=1a2b3c4d5e6f708192a3b4c5d6e7f8091a2b3c4d`
- `200` `/rest/api/latest/projects/PAY/repos/payments-service/raw/tests/test_currency.py?at=c0ffee11223344556677889900aabbccddeeff00`
- `200` `/rest/api/latest/projects/PAY/repos/payments-service/raw/src/payments/service.py?at=1a2b3c4d5e6f708192a3b4c5d6e7f8091a2b3c4d`
- `200` `/rest/api/latest/projects/PAY/repos/payments-service/raw/config/app.yaml?at=7f3e2d1c0b9a88776655443322110ffeeddccbba`
- `200` `/rest/api/latest/projects/PAY/repos/payments-service/raw/src/payments/service.py?at=7f3e2d1c0b9a88776655443322110ffeeddccbba`
