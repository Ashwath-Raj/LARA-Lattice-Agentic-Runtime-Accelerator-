# Portable release and demo checklist

Record the revision, profile and observed results for each release. Use a clean workspace with synthetic data for demonstrations.

## Build and package

- [ ] Confirm the LARA quality gate and all three installers passed for the intended commit. For a GitHub delivery, [verify both artifacts and their attestations](../docs/CI_CD.md#download-and-verify). Confirm the published tag and signed build target the same version merge. Use **verify only** for a read-only check.
- [ ] Review the diff and confirm that secrets, real records, local databases, exports and model files are absent.
- [ ] Build the workbench with `python3 run.py --build-only`. Check the [API and workspace contracts](../contracts/) against the committed schemas.
- [ ] Choose the delivery target. For a ZIP, follow the [packaging guide](../docs/README.md#package-a-clean-release) and retain the checksum and `REVISION`. For a container, build the required [driver set](../docs/DEPLOYMENT.md#choose-records-and-attachments-separately).
- [ ] Start the delivered copy in a clean directory or volume. Confirm `/health/live`, `/health/ready` and the signed-in runtime panel reflect the selected profile. Check that state survives a restart.
- [ ] After publication, confirm [Verify public downloads](../docs/CI_CD.md#promote-a-checked-build) passed for the tag before deployment.

## Walk through the synthetic cases

- [ ] Choose **Operator**. Open inspection `INS-204` on `P-204`, attach the [sample note](../data/examples/inspection-note.md) and clear maintenance preparation.
- [ ] Inspect the evidence, units, effective procedure, specialist outputs and verification results. If review is needed, explain the unresolved item and follow a linked revision. Distinguish a rules run from model inference.
- [ ] Start incident `INC-204` with maintenance preparation enabled. Compare the recorded Information Highway with the same plan resolved by a supervisor. Show the effect of the viewer's permissions.
- [ ] For a verified draft, open **Approvals** as a different supervisor and enter a reason. Confirm only a simulated approval creates a receipt. Inspect the decision in the timeline and audit history.
- [ ] Open **Export case** and check the printable report and JSON snapshot. Use the [offline walkthrough](../PREVIEW.html) if the live demo is unavailable. Identify screenshots as a recorded example.
- [ ] If presenting Evolution Lab, show the evaluated version, its parent and the administrator decision separately. Keep promotion and rollback inside the demonstration workspace.

## Before deploying to a shared service

- [ ] Use the [production checklist](../docs/DEPLOYMENT.md#before-serving-a-private-workspace). Provision real accounts in a separate store with demo login disabled, secure cookies, HTTPS and a persistent secret.
- [ ] Confirm model data policy, storage access, recovery procedure and the exact deployment revision. Keep the optional sandbox disabled unless it has been independently provisioned.
- [ ] Record the previous image or package, compatible configuration and backup location privately. Check restoration in isolation before replacing the running service.
