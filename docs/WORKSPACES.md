# Bring a workspace into LARA

A workspace contains approved asset, report, procedure and maintenance records. People, roles and secrets are provisioned separately. Use the [JSON Schema](../contracts/workspace.schema.json) and [fictional workshop](../data/examples/workspace.json) to prepare an export from an existing system. The import is a versioned snapshot. It will not contact a source system or send work orders.

## Try a separate workspace locally

The following POSIX shell commands use a new data directory and turn off one-click demo sign-in. Run them from the repository root in the same shell. On Windows, set the process variables in PowerShell and use `.venv\Scripts\python.exe`. Leave your original demo store untouched.

```sh
export LARA_DATA_DIR=.lara/training
export LARA_REPOSITORY=sqlite
export LARA_STORAGE=local
export LARA_DEMO=false
python3 run.py --build-only
.venv/bin/python -m scripts.import_workspace data/examples/workspace.json --validate-only
.venv/bin/python -m scripts.import_workspace data/examples/workspace.json
```

Validation checks the snapshot and prepares the source index without opening the database. Installation creates graph version 1 and prints the manifest hash. The built-in `demo-enterprise` tenant is reserved. The example uses `example-workshop` with `synthetic=true`, which is rejected in production.

### Give two people separate accounts

Use a different password for each account. Passwords are entered at an interactive prompt and must be 16–512 characters. A deployment secret can supply `LARA_BOOTSTRAP_PASSWORD` to a single bootstrap process. Keep passwords out of arguments, files and shell history.

```sh
.venv/bin/python -m scripts.bootstrap_principals \
  --tenant example-workshop --principal-id training-operator \
  --display-name "Training Operator" --role operator \
  --project training --department operations --clearance internal

.venv/bin/python -m scripts.bootstrap_principals \
  --tenant example-workshop --principal-id training-reviewer \
  --display-name "Training Reviewer" --role supervisor \
  --project training --department operations --clearance internal

python3 run.py --rules --port 8081
```

Open [the training instance](http://127.0.0.1:8081/) and sign in with the principal ID and password. Choose `INS-31` or `INC-31` for `FAN-31`. Use another browser profile for a simultaneous reviewer session. Browsers share cookies between ports on the same host. Use separate profiles when keeping local instances open together. For local inference start without `--rules` after configuring Ollama.

Principal IDs are unique across the entire store. Re-running bootstrap retains an existing account unless `--force-reset` is supplied. That option replaces the profile and password, increments the credential version and invalidates earlier sessions. Check the tenant, project, role, department and clearance before resetting.

| Role | Responsibilities |
| --- | --- |
| `operator` | Open cases, upload supporting files, request review and give feedback within scope. |
| `supervisor` | Investigate and review eligible work from others in the same project and department. Self-approval is blocked. |
| `runtime_admin` | Manage resource availability and controlled strategy changes. This role alone cannot approve maintenance. Operational evidence still requires a matching scope. |
| `auditor` | Read permitted audit history and pilot measures. Use a dedicated account with this role only. |

## Disable a provisioned account

Use the workspace administrator's shell with the same configuration as the service. Pass a short reason suitable for the audit history. The command line can also be visible in shell history. For example, to withdraw the training account after the exercise, run the following.

```sh
.venv/bin/python -m scripts.disable_principal --tenant example-workshop \
  --principal-id training-operator --reason "Training access ended"
```

Disabling removes the stored password hash, advances the credential version and records the reason. The next authenticated request fails. Active work rechecks the account before further delegation. A supervisor cannot accept a draft under the old grant. This cannot retract data already sent to a model. The original actor ID, cases and audit events remain available under the usual access rules.

Disabled accounts remain visible under **Governance → Identities** for administrators. To reinstate an account, rerun the original bootstrap command with the intended role and scope, add `--force-reset` and supply a new password. Existing sessions stay invalid. Disabling the last active account leaves the workspace unavailable until an account is provisioned.

## Prepare a real snapshot

1. Export one tenant using `format: lara.workspace.v1` and set `synthetic` accurately. Separate training and operational data. Keep private source files outside the source tree.
2. Define `assets` with stable uppercase identifiers, department, project, site, last verification time and an `operating_envelope` keyed by measurement. An envelope entry needs a unit and numeric review threshold. Project and department are case-sensitive.
3. Provide `incidents` and `inspections` arrays with at least one report between them. Every report references a registered asset. Each observation needs a metric, unit, value and timezone-aware timestamp no later than the report timestamp. Duplicate measurements and incompatible units are rejected.
4. Include exactly one effective `CURRENT` procedure per asset. Supply its document ID, revision, effective date and content. Keep previous revisions `OBSOLETE`. The runtime will not use a superseded procedure as the active one.
5. Include a `maintenance_history` array, even if empty. Optional `vendor_contracts` are classified confidential and restricted to incident work under role and clearance checks. Imported records cannot install tools, agent instructions, accounts or roles.
6. Select the same storage profile as your application. Validate the file, inspect any reported field paths, then install. Provision principals whose project and department match the imported assets. An empty store or a workspace without an active member will fail the readiness probe.

Use the required driver profile when building. For example, `python3 run.py --adapters portable --build-only` installs PostgreSQL and S3 dependencies. Environment settings are read by the import and account commands as well as the server.

For Compose, mount an absolute path to the private snapshot read-only for the import job. Keep the mount out of the running web service.

```sh
docker compose run --rm -v /private/workspace.json:/input.json:ro \
  lara python -m scripts.import_workspace /input.json --validate-only
docker compose run --rm -v /private/workspace.json:/input.json:ro \
  lara python -m scripts.import_workspace /input.json
```

Use `docker compose run --rm lara python -m scripts.bootstrap_principals` with the same account arguments as above, adapted to the imported scope. Poll `/health/ready` after setup.

## Update an existing workspace

Use the current graph version shown in the workbench. To install a full replacement snapshot when the version is 3, run the following after validating it.

```sh
.venv/bin/python -m scripts.import_workspace /private/workspace.json --expected-version 3
```

A concurrent update causes a conflict. Reconcile your snapshot with the latest graph before retrying. Installation records a new manifest hash and audit event and retains manual availability changes. Previous traces remain historical records. New resolutions use the new graph version. Revisit pending drafts after a source or permission change and start a fresh attempt when needed.

Workspace replacement is separate from deletion and retention. Keep earlier inputs and private backups according to your retention policy. An import does not erase historical cases or constitute a purge of earlier source data.
