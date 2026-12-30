# ApiSentinel compatibility rules

[API-9](https://apisentinel.youtrack.cloud/issue/API-9)

This catalogue defines the expected behavior of the Rust core. The [Python PoC](https://github.com/pythonsogood/api-sentinel-poc/tree/5d0d5e3bb00e16ad68fe37c1456f3c3db0ec2d60) implements a subset. The catalogue covers classification. [Architecture](ARCHITECTURE.md) defines component responsibilities and the [CLI policy](CLI.md) defines process behavior. Consumer declarations can explain who may be affected. They never change a compatibility verdict.

## Decision procedure

Compare the baseline with the revision from the perspective of an existing client. Keep the other constraints fixed when judging a single change.

- **Request.** The revision must accept every supported request the baseline allowed. One previously valid request that fails is enough to show a break.
- **Response.** Every response the revision permits must satisfy the old guarantees. One newly possible response that an old client cannot accept is enough to show a break.
- **Breaking** records a lost guarantee. **NonBreaking** records a change that preserves the relevant guarantee under the assumptions below. **PotentiallyBreaking** records a supported change whose practical effect depends on undocumented handling. It is a warning.
- **NoChange** is test shorthand for zero findings. **Incomplete** describes the assessment, never a finding severity. A missing rule must not become a warning or a safe verdict.

Clients send documented request fields and tolerate additional response fields. They rely on required fields and declared value domains. Removing documentation for an optional response field or a request field leaves uncertain behavior. An actual client failure cannot be inferred from a schema alone.

## Supported input and matching

Use two local UTF-8 JSON or YAML [OpenAPI 3.0.x](https://spec.openapis.org/oas/v3.0.4.html) documents. Compare ordinary HTTP operations under paths. Match by exact path template and lowercase HTTP method. A renamed template produces a removal and an addition. Ignore mapping order, required-list order, enum order and documentation-only changes. Compare resolved uses rather than component names. An unused definition alone produces no finding.

For matched operations compare schema-based parameters and application/json object bodies. Compare responses separately by explicit HTTP status. Keep the operation, direction, status, media type, parameter location and property path where applicable. Resolve document-local JSON Pointer references per use. Escape ~ as ~0 and / as ~1 in property names. Track the active reference chain so ordinary reuse is not mistaken for a cycle. Stop unresolved or cyclic branches with a diagnostic and an incomplete assessment. Never fetch external references.

## Operations and parameters

| Change                                             | Verdict                   | Reason and control                                                                              |
| -------------------------------------------------- | ------------------------- | ----------------------------------------------------------------------------------------------- |
| Remove an operation                                | Breaking                  | An existing call loses its target. Adding another method cannot restore it.                     |
| Add an operation                                   | NonBreaking               | Existing calls remain available. An unchanged method/path produces no finding.                  |
| Add a required parameter                           | Breaking                  | Old requests omit it. Adding an optional parameter keeps those calls valid.                     |
| Add an optional parameter                          | NonBreaking               | Omission remains valid. Requiring it later breaks callers that omit it.                         |
| Remove a declared parameter                        | PotentiallyBreaking       | A client may still send it. Unchanged declarations produce no warning.                          |
| Change parameter requiredness or value type/domain | Apply request rules below | A newly required query value breaks calls without it. Relaxing the requirement preserves calls. |

Emit one operation finding for an added or removed operation. Do not enumerate its descendants. Merge path-level parameters with operation overrides by (in, name). Match header names case-insensitively. Match query, path and cookie names exactly. A rename or relocation is a removal and an addition. Path parameters must remain required. Invalid declarations fail input validation. Support explicitly typed, non-null scalar parameters using default serialization, including scalar enums. Parameter content, complex serialization and ambiguous null encodings are outside this baseline.

## JSON properties

| Change                   | Request             | Response            | Justification                                                            |
| ------------------------ | ------------------- | ------------------- | ------------------------------------------------------------------------ |
| Add required property    | Breaking            | NonBreaking         | Old senders omit it. Old readers ignore the new key.                     |
| Add optional property    | NonBreaking         | NonBreaking         | Neither side has to supply or read it.                                   |
| Remove required property | PotentiallyBreaking | Breaking            | Servers may ignore or reject the old key. Clients lose a promised value. |
| Remove optional property | PotentiallyBreaking | PotentiallyBreaking | A sender may still supply it or a reader may have used it when present.  |
| Optional to required     | Breaking            | NonBreaking         | Omission now fails on input. Output gains a guarantee.                   |
| Required to optional     | NonBreaking         | Breaking            | Old requests still work. Output can now omit the value.                  |

Only compare requiredness separately when the property exists on both sides. A parent addition or removal subsumes its subtree. Nested requiredness applies when the containing object is present. For example, making profile.email optional in a response allows a present profile without email, even when profile itself is optional.

## Types, enums, arrays and nullability

| Change                                     | Request                         | Response                         | Witness or control                                                              |
| ------------------------------------------ | ------------------------------- | -------------------------------- | ------------------------------------------------------------------------------- |
| integer to number                          | NonBreaking                     | Breaking                         | 0.5 is newly possible. Every old integer still fits.                            |
| number to integer                          | Breaking                        | NonBreaking                      | 0.5 is no longer accepted. Every new output remains numeric.                    |
| Disjoint types, including array to scalar  | Breaking                        | Breaking                         | A string and a list of strings cannot substitute for each other.                |
| Enlarge enum or remove restriction         | NonBreaking                     | Breaking                         | Adding b to {a} allows an output old readers do not recognize.                  |
| Shrink enum or introduce restriction       | Breaking                        | NonBreaking                      | Restricting strings to {a} rejects an old input b.                              |
| Replace enum members with gains and losses | Breaking                        | Breaking                         | A removed member breaks input and a new one breaks output.                      |
| Allow null                                 | NonBreaking                     | Breaking                         | An old reader may now receive null. Existing values stay valid.                 |
| Disallow null                              | Breaking                        | NonBreaking                      | A previously valid null request can fail. The output guarantee tightens.        |
| Change array items                         | Apply request rules recursively | Apply response rules recursively | A single incompatible element is sufficient. An unchanged array has no finding. |

Compare explicit string, integer, number, boolean, object and array types. Arrays have one homogeneous items schema. Recurse through nested objects and arrays. Treat container and item nullability separately. In fixture paths, * denotes an array item step, not a literal JSON Pointer token. Preserve the actual schema pointer to items for diagnostics.

For scalar enums compare sets of typed values. Missing enum means the full declared domain. Order alone is irrelevant. Missing nullable means false. Presence and nullability are independent. Omitted email and email set to null are different cases. If enum and nullable coexist, null is allowed only when the explicit type permits null and the enum includes it. Compare effective domains, so a redundant change that leaves the domain identical produces no finding. If combined constraints prevent establishing inclusion, report incomplete.

## Unsupported semantics and completion

A malformed document, unsupported version or unreadable input fails with a file-specific diagnostic. For a valid contract, mark the assessment incomplete if a required comparison depends on an unsupported construct. Examples include changed status sets, wildcard or default responses, changed whole-body presence or requiredness, unsupported media types, composition, discriminators, schema-valued or closed additionalProperties, directional readOnly/writeOnly behavior, formats, patterns, bounds, array length or uniqueness constraints and unresolved references. Security requirements, callbacks and response headers are outside this profile. If their changes affect the requested assessment, report the limitation explicitly.

Retain established findings where possible. Report the affected operation, schema location and reason. Do not infer compatibility for an unassessed branch. A complete comparison returns 1 if any finding is Breaking and 0 otherwise, including warnings alone. Failure or incomplete mandatory analysis returns 2 even if another branch already produced a breaking finding.

## Acceptance evidence

[Reference cases](../tests/fixtures/api-9.json) contain 63 independent baseline/revision pairs, expected outcomes and reasons. Labels follow the client guarantees above and are specified separately from the comparator. These are development examples, excluded from the held-out evaluation set. No independent human review is claimed.

- op-* and same-operation check operation presence. param-* and same-parameter cover presence, requiredness, value restrictions and header identity.
- abs-_, req-_ and opt-* check field presence in both directions. nested-* checks a reused rule at a deeper location.
- widen-_, narrow-_, disjoint-_, enum-_, null-* and array-* check directional value constraints. control-* and same-* guard against false positives. unsupported checks a constraint that must prevent a safe result.
- The PoC suite also exercises shared references, reordered keys, escaped pointers and error precedence. Its examples/old.yaml and examples/new.yaml apply the same Profile change to both sides of POST /profile. The request remains compatible and response 200 loses the email guarantee.

The [checker](../tests/check_api9.py) validates all input documents and runs the 27 cases marked poc_check against the pinned PoC. The other 36 specify target behavior only. The PoC does not implement parameter comparison, arrays, enums or nullable semantics. Never interpret a successful PoC run as coverage of those features.

From the main repository root with a sibling api-sentinel-poc checkout at 5d0d5e3, run:

```sh
uv run --project ../api-sentinel-poc --locked python tests/check_api9.py ../api-sentinel-poc
```

Run the original suite from the PoC directory with `uv run --locked pytest -q`. The expected counts are 27 catalogue checks and 43 original tests. The suites overlap in behavior.
