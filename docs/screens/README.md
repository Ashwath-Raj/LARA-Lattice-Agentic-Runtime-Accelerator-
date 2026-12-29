# A pump inspection and a pending decision

[Run LARA](../../README.md#start-locally) · [How routing works](../RUNTIME.md#information-highways) · [Configure a workspace](../WORKSPACES.md)

These 16 captures from LARA 2.1.0 follow two synthetic investigations of pump `P-204` at Northstar. The workbench ran with local Gemma through Ollama. Select an image for the full view. A fresh installation starts with the source data and no prior attempts.

## The operator starts with a record

Maya chooses an inspection or incident and identifies the asset. Each attempt has its own trace. Use the workflow and status filters together, then sort by update time to compare attempts. The home screen shows the latest case alongside other work awaiting review.

| Choose an identity | Check the workbench |
| --- | --- |
| [![Demo sign-in with role choices](signin.png)](signin.png) | [![Overview with local model status and pending review](workbench.png)](workbench.png) |
| **Find previous attempts** | **Prepare a new investigation** |
| [![Investigation queue with attempts and outcomes](queue.png)](queue.png) | [![Investigation intake with record selection](intake.png)](intake.png) |

## Inspection INS-204

Vibration measured **7.2 mm/s** against a review threshold of **7 mm/s**. Bearing temperature reached **81 °C** against **80 °C**. Both comparisons use the effective procedure, `SOP-MNT-014` revision 3.2. The evidence supports a human review. The cause remains unresolved.

The second attempt included six evidence items, including a [field note](../../data/examples/inspection-note.md). The three specialist calls completed and all six verification checks passed. This findings-only review closed without a maintenance request.

Choose Verification from the case to trace its selected path. Expand the map or switch to the list to inspect each connection.

| Findings and measurements | Verification path |
| --- | --- |
| [![Readings, procedure and unresolved cause](case.png)](case.png) | [![Inspection sources, specialist agents, skills and calculator](highways.png)](highways.png) |

## Incident INC-204

An operator prepared a maintenance draft after investigating vibration on the same pump. When Ravi opens **Information Highways** as a supervisor, he can compare the original route with a fresh resolution under his own permissions.

| Maya · 11 selected nodes | Ravi · 13 selected nodes |
| --- | --- |
| [![The recorded route for Maya’s incident investigation](recorded.png)](recorded.png) | [![Ravi’s route adds the vendor contract and the simulated request tool](compare.png)](compare.png) |

The extra access belongs to Ravi. The original draft still uses Maya’s evidence. This capture ends with the request **awaiting an independent decision**. Approval produces a simulated receipt and cannot dispatch maintenance.

| Specialist responsibilities | Pending supervisor decision |
| --- | --- |
| [![Agent Fleet with versions and delegated resources](agents.png)](agents.png) | [![Supervisor review of a maintenance draft](approval.png)](approval.png) |

## How the runtime is governed

An administrator can inspect a policy decision, change resource availability with a reason and evaluate a bounded strategy proposal. Promotion and rollback each require an explicit decision. The [evaluation guide](../RUNTIME.md#pilot-measures-and-evolution) explains the limits of these checks.

| Governance | Evolution Lab |
| --- | --- |
| [![Governance view with identity and access information](governance.png)](governance.png) | [![Evolution Lab displaying a proposal and version history](evolution.png)](evolution.png) |

## Follow the trace

Reviewers can find a case by its trace ID. The measures come from observed events and include time spent waiting in the queue. The case export records the evidence and decision status visible to the person exporting it.

| Audit events | Pilot measures |
| --- | --- |
| [![The event timeline for an investigation](timeline.png)](timeline.png) | [![Observed case durations and model usage](measures.png)](measures.png) |

<table>
  <thead>
    <tr><th>Printable case report</th><th>Phone view</th></tr>
  </thead>
  <tbody>
    <tr>
      <td width="74%"><a href="report.png"><img src="report.png" alt="Printable findings sheet and evidence ledger"></a></td>
      <td width="26%"><a href="mobile.png"><img src="mobile.png" alt="Inspection measurements on a narrow screen"></a></td>
    </tr>
  </tbody>
</table>

For an offline copy, open [PREVIEW.html](../../PREVIEW.html) from the extracted project. It includes this tour and the original Bright Lattice artwork.
