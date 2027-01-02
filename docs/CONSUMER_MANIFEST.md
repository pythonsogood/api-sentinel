# Consumer manifest v1

[API-10](https://apisentinel.youtrack.cloud/issue/API-10) - Functional requirements 5-7 and 16.

## Example

One UTF-8 YAML document describes one consumer's dependencies on one provider.
This example declares use of `email` in a JSON response:

```yaml
version: 1
provider: user-service
consumer: billing-service
coverage: complete
freshness: current

dependencies:
  - method: GET
    path: /users/{id}
    responses:
      - status: "200"
        media_type: application/json
        fields:
          - /email
```

## Input and validation

| Key                    | Type and validation                                                                                                                                                                                              |
| ---------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `version`              | Required integer; only `1` is supported. Boolean and floating-point YAML scalars are not integers.                                                                                                               |
| `provider`, `consumer` | Required strings matching `^[a-z0-9][a-z0-9_-]{0,63}$` over the entire value. Compare exactly; do not trim or fold case.                                                                                         |
| `coverage`             | Optional string: `complete`, `partial`, or `unknown`. Omission means `unknown`.                                                                                                                                  |
| `freshness`            | Optional string: `current`, `stale`, or `unknown`. Omission means `unknown`.                                                                                                                                     |
| `dependencies`         | Optional nonempty operation list. Omission means provider-only evidence.                                                                                                                                         |
| `method`               | Required operation string: `GET`, `PUT`, `POST`, `DELETE`, `OPTIONS`, `HEAD`, `PATCH`, or `TRACE` (OpenAPI 3.0.x operations).                                                                                    |
| `path`                 | Required operation string: exact OpenAPI path template starting with `/`, with no whitespace, control characters, query, or fragment. Template expressions use paired braces around a nonempty name without `/`. |
| `responses`            | Optional nonempty response selection list within an operation. Omission means endpoint-only evidence.                                                                                                            |
| `status`               | Required response selection string: an explicit three-digit code from `100` through `599`. Quote it in YAML; wildcards and `default` are unsupported.                                                            |
| `media_type`           | Required response selection string: `application/json` only.                                                                                                                                                     |
| `fields`               | Required nonempty list of unique response field location strings, as defined below.                                                                                                                              |

Reject malformed YAML, multiple documents, aliases, duplicate mapping keys, non-string
mapping keys, unknown properties at any level, and explicit `null` in place of any
field. Quote strings that could otherwise resolve to another YAML scalar type. The
[Draft 2020-12 schema](../schemas/consumer-manifest.v1.schema.json) validates the
parsed structure; it does not apply defaults, validate YAML syntax, distinguish
parsed integer scalars from integral floats, or enforce uniqueness by composite key.

Reject duplicate `(method, path)` pairs within a manifest, duplicate
`(status, media_type)` pairs within an operation, and duplicate field locations
within a selection. Reject duplicate `(provider, consumer)` identities across the
supplied files, even if their contents differ. The same consumer can appear once
for each of several providers.

### Provider binding

For a comparison with `--consumers`, `--provider` is required and uses the same
identifier syntax. Validate all supplied manifests, including cross-file identity
uniqueness, before selecting the exact provider. A valid manifest for another
provider is skipped with a diagnostic identifying its source and provider; it
cannot match even if all other coordinates agree. An invalid supplied manifest
is an input failure (exit code `2` under the [CLI policy](CLI.md)), even if it
claims another provider.

Distinguish omitted consumer input (**No consumer data supplied**), a supplied
empty directory (diagnose no manifests), and supplied manifests with no matching
provider (diagnose no selected declarations). All three allow contract-only
results and none establishes that zero consumers are affected. A selected valid
manifest with no dependency match is a separate case. Consumer evidence never
changes the contract compatibility classification.

## Locations and evidence

Match the uppercase manifest method to the corresponding lowercase OpenAPI
method and preserve the exact path template. Do not substitute path values or
normalize a renamed template. Field evidence additionally requires response
direction, exact status and media type, and the field location relative to the
response body root.

Locations start with `/` and use slash-separated JSON Pointer-style tokens:
escape `~` as `~0` and `/` within a name as `~1`. Reject other `~` escapes,
the empty root pointer, and URI-fragment form. `/` denotes an empty property
name, not the root. For example, `/address/city` selects a nested field, and
`/a~1b/~0label` selects `~label` inside `a/b`. As in the
[compatibility rules](COMPATIBILITY_RULES.md), `*` as an entire token denotes
one homogeneous array item step (`/items/*/id`); this is not standard JSON
Pointer. Numeric tokens denote object keys, not array indexes. A literal `*`
property name cannot be selected in v1.

Resolve removed operation and field targets against the **baseline**, not the
revision. For a field finding that subsumes a removed subtree, a declaration
under that subtree also matches, by whole tokens; a sibling or ancestor alone
does not. For a removed operation, any declaration of that exact operation
matches, including a field selection on it. Do not manufacture separate child
findings. V1 does not describe request-field or parameter dependencies.

`complete` means the author claims all dependencies in the supported scope are
listed for this provider; `partial` means only some are listed; `unknown` means
completeness is not known. `current` means the author claims the declaration is
up to date; `stale` means it is known to be outdated; `unknown` means its age is
not established. There is no timestamp, expiry, or system-clock inference.

For a removed response field, apply the first applicable rule per consumer:

1. A matching field with `current` freshness gives **Confirmed dependency match**.
   Partial or unknown coverage does not negate an explicit current match.
2. A matching field with `stale` or `unknown` freshness gives **Potential impact**,
   as does a matching endpoint-only declaration at any freshness.
3. A provider-only declaration gives **Unknown impact**.
4. Otherwise give **No recorded match**. A field selection for a different field,
   response, or endpoint does not fall back to endpoint-only evidence. No recorded
   match does not mean safe or unaffected, including under `complete` coverage.

For a removed operation, apply the same rules except that the operation match
itself can confirm a dependency when current, or give potential impact otherwise.
Retain the source declaration and effective coverage and freshness for the result;
flag stale declarations even when they do not match. A confirmed match describes
explicit current-declared dependence, not a verified runtime failure.

The [example manifests](../examples/consumers/) target removal of the required
`/email` field in `GET /users/{id}`, response `200 application/json`:

| Consumer          | Expected evidence                                                        |
| ----------------- | ------------------------------------------------------------------------ |
| `billing-service` | Confirmed dependency match: explicitly declares `/email` and is current. |
| `mobile-backend`  | Potential impact: declares the endpoint but not its fields.              |
| `web-client`      | No recorded match: lists `/id` under partial coverage.                   |
| `partner-adapter` | Unknown impact: declares only the provider.                              |

## Verification

The [fixtures](../tests/fixtures/api-10.json) record expected results and reasons
separately from the [checker](../tests/check_api10.py). Inputs use inline YAML
or a named example with optional edits: `[address, value]` sets a key or list
index (`"-"` appends); `[address]` deletes it. Omitted `inputs` represents no
consumer input; `{}` represents an empty directory. The checker validates the
schema and YAML examples, exercises validation boundaries, and checks removal
evidence against small normalized baseline/revision snapshots. It does not
parse OpenAPI, compute a general diff, or exercise the future Rust loader,
CLI, or report engine.

From the repository root with the same sibling `api-sentinel-poc` checkout
used for the [API-9 checks](COMPATIBILITY_RULES.md#acceptance-evidence), run:

```sh
uv run --project ../api-sentinel-poc --locked python tests/check_api10.py
```

The checker uses the PoC's locked Python dependencies, not its comparator.
It does not need the PoC directory as a script argument.
