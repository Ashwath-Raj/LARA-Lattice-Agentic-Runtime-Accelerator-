# LARA · Lattice Agentic Runtime Accelerator

LARA turns an operational request into a reviewable investigation. The workbench connects a request, permitted evidence, specialist reasoning, human decisions and the resulting audit trail. The runtime serves the React app and the versioned FastAPI API from the same origin.

## Portable edition

The deployment boundary is the application, its private data directory or configured backing services, and a model endpoint chosen by the operator. The local profile uses synthetic records, persistent storage and local inference. Hosting, storage and inference are independent decisions. Google Cloud is optional.

The original buildathon pack in [docs/history](docs/history/GOOGLE_CLOUD_BUILD_PACK.md) and the numbered buildathon plans describe the earlier cloud target. Their provider restrictions, submission steps, personal deployment targets and time limits are historical. Use this README and the current configuration for this branch.

## Product references

- [Bright Lattice design language](DESIGN.md) and [visual reference](references/provided-visual-reference.png)
- [Workbench and authority console](docs/08_UX_FLOW_AND_SCREEN_SPEC.md)
- [Information Highways](docs/04_INFORMATION_HIGHWAYS_SPEC.md)
- [Roles and delegation](docs/06_IDENTITY_RBAC_ABAC_SPEC.md)
- [Incident and inspection scenario](docs/07_SYNTHETIC_DATA_AND_SOP_SPEC.md)
- [Controlled evolution](docs/05_EVOLUTION_ENGINE_SPEC.md)

Maintenance requests are **simulated**. A separate supervisor reviews the evidence and decides whether to approve a simulated request. Physical equipment control and production dispatch are unsupported.
